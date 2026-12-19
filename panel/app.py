import json
import os
import re
import secrets
import time
from contextlib import asynccontextmanager, closing
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Annotated

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from panel import db, faults, rating

load_dotenv()

PANEL_USER = os.environ.get("PANEL_USER", "")
PANEL_PASS = os.environ.get("PANEL_PASS", "")
IDLE_MIN = float(os.environ.get("PANEL_SESSION_IDLE_MIN") or 5)
COOKIE = "PDSESSID"
TABS = ["summary", "drivers", "vehicles", "address", "history"]

SESSIONS = {}


@asynccontextmanager
async def lifespan(app):
    if not Path(db.db_path()).exists():
        db.reset()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.middleware("http")(faults.middleware)
app.include_router(faults.router)
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
templates.env.filters["money"] = lambda cents: f"${cents / 100:,.2f}"
templates.env.globals["rid"] = lambda: "f" + secrets.token_hex(3)


def render(request, name, **context):
    context["fault_popup"] = faults.popup_html(request, name)
    return templates.TemplateResponse(request, name, context)


def require_session(request: Request) -> str:
    sid = request.cookies.get(COOKIE)
    session = SESSIONS.get(sid)
    now = time.monotonic()
    if session is None or now - session["seen"] > IDLE_MIN * 60 or faults.session_dies(request):
        SESSIONS.pop(sid, None)
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    session["seen"] = now
    return sid


SessionId = Annotated[str, Depends(require_session)]


@app.get("/login")
def login_form(request: Request):
    return render(request, "login.html", error="")


@app.post("/login")
def login(request: Request, lgn_u: Annotated[str, Form()] = "", lgn_p: Annotated[str, Form()] = ""):
    ok = (
        bool(PANEL_PASS)
        and secrets.compare_digest(lgn_u.encode(), PANEL_USER.encode())
        and secrets.compare_digest(lgn_p.encode(), PANEL_PASS.encode())
    )
    if not ok:
        return render(request, "login.html", error="Invalid username or password. (ERR 401-A)")
    sid = secrets.token_hex(16)
    SESSIONS[sid] = {"user": lgn_u, "seen": time.monotonic()}
    response = RedirectResponse("/policies", status_code=303)
    response.set_cookie(COOKIE, sid, httponly=True)
    return response


@app.get("/logout")
def logout(request: Request):
    SESSIONS.pop(request.cookies.get(COOKIE), None)
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(COOKIE)
    return response


@app.get("/")
def home(sid: SessionId):
    return RedirectResponse("/policies", status_code=303)


FORMS = {
    "address": [("Street", "ga_s1"), ("City", "ga_c2"), ("State", "ga_st3"), ("ZIP", "ga_z4")],
    "add_driver": [
        ("First Name", "dr_fn"),
        ("Last Name", "dr_ln"),
        ("Date of Birth", "dr_dob"),
        ("License Number", "dr_lic"),
        ("License State", "dr_ls"),
        ("Relation", "dr_rel"),
    ],
    "remove_driver": [],
    "replace_vehicle": [("New VIN", "vh_vin"), ("Year", "vh_yr"), ("Make", "vh_mk"), ("Model", "vh_md")],
}
TITLES = {
    "address": "Address Change",
    "add_driver": "Add Driver",
    "remove_driver": "Remove Driver",
    "replace_vehicle": "Replace Vehicle",
}
TAB_OF = {"address": "address", "add_driver": "drivers", "remove_driver": "drivers", "replace_vehicle": "vehicles"}
SAVE_ORDER = {"address": 0, "add_driver": 1, "remove_driver": 1, "replace_vehicle": 2}


def is_iso_date(text):
    try:
        return date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


def load_state(conn, policy_id):
    policy = conn.execute("SELECT * FROM policies WHERE id = ?", (policy_id,)).fetchone()
    if policy is None:
        raise HTTPException(status_code=404, detail="Policy not found")
    drivers = conn.execute("SELECT * FROM drivers WHERE policy_id = ? ORDER BY id", (policy_id,)).fetchall()
    vehicles = conn.execute("SELECT * FROM vehicles WHERE policy_id = ? ORDER BY id", (policy_id,)).fetchall()
    return dict(policy), [dict(d) for d in drivers], [dict(v) for v in vehicles]


def get_draft(sid, policy_id):
    draft = SESSIONS[sid].get("draft")
    if draft and draft["policy_id"] == policy_id:
        return draft
    return None


def need_draft(sid, policy_id):
    draft = get_draft(sid, policy_id)
    if draft is None:
        raise HTTPException(status_code=303, headers={"Location": f"/policy/{policy_id}"})
    return draft


def parse_change(kind, values, policy, drivers, vehicles):
    """Returns (change, error). change carries the staged data plus display lines."""
    v = lambda name: values.get(name, "").strip()
    target = v("target_id")
    if kind == "address":
        new = {"street": v("ga_s1"), "city": v("ga_c2"), "state": v("ga_st3").upper(), "zip": v("ga_z4")}
        if not all(new.values()):
            return None, "ERR 0x0E: all fields are required"
        if not re.fullmatch(r"[A-Z]{2}", new["state"]):
            return None, "ERR 0x1A: State must be 2 letters"
        if not re.fullmatch(r"\d{5}", new["zip"]):
            return None, "ERR 0x1B: ZIP must be 5 digits"
        lines = [
            (label, policy[f"garaging_{key}"], new[key])
            for label, key in (("Street", "street"), ("City", "city"), ("State", "state"), ("ZIP", "zip"))
        ]
        return {"kind": kind, **new, "lines": lines}, ""
    if kind == "add_driver":
        new = {
            "first": v("dr_fn"),
            "last": v("dr_ln"),
            "dob": v("dr_dob"),
            "license_no": v("dr_lic"),
            "license_state": v("dr_ls").upper(),
            "relation": v("dr_rel"),
        }
        if not all(new.values()):
            return None, "ERR 0x0E: all fields are required"
        if not is_iso_date(new["dob"]):
            return None, "ERR 0x1C: Date of Birth must be YYYY-MM-DD"
        if not re.fullmatch(r"[A-Z]{2}", new["license_state"]):
            return None, "ERR 0x1A: License State must be 2 letters"
        if new["relation"] not in ("self", "spouse", "child", "other"):
            return None, "ERR 0x1F: invalid Relation"
        text = f"{new['first']} {new['last']}, DOB {new['dob']}, {new['relation']}"
        return {"kind": kind, **new, "lines": [("Add Driver", "", text)]}, ""
    if kind == "remove_driver":
        old = next((d for d in drivers if str(d["id"]) == target), None)
        if old is None:
            return None, "ERR 0x30: driver not found"
        text = f"{old['first']} {old['last']}, DOB {old['dob']}"
        return {"kind": kind, "driver_id": old["id"], "lines": [("Remove Driver", text, "(removed)")]}, ""
    old = next((x for x in vehicles if str(x["id"]) == target), None)
    if old is None:
        return None, "ERR 0x31: vehicle not found"
    new = {"vin": v("vh_vin").upper(), "year": v("vh_yr"), "make": v("vh_mk"), "model": v("vh_md")}
    if not all(new.values()):
        return None, "ERR 0x0E: all fields are required"
    if len(new["vin"]) != 17:
        return None, "ERR 0x1D: VIN must be 17 characters"
    if not re.fullmatch(r"(19|20)\d\d", new["year"]):
        return None, "ERR 0x1E: Year must be 4 digits"
    new["year"] = int(new["year"])
    lines = [
        ("Replace Vehicle", f"{old['year']} {old['make']} {old['model']} {old['vin']}",
         f"{new['year']} {new['make']} {new['model']} {new['vin']}"),
    ]
    return {"kind": kind, "vehicle_id": old["id"], **new, "lines": lines}, ""


def project(policy, drivers, vehicles, changes):
    policy, drivers, vehicles = dict(policy), list(drivers), list(vehicles)
    for c in sorted(changes, key=lambda c: SAVE_ORDER[c["kind"]]):
        if c["kind"] == "address":
            policy.update(garaging_street=c["street"], garaging_city=c["city"], garaging_state=c["state"], garaging_zip=c["zip"])
        elif c["kind"] == "add_driver":
            drivers.append({"id": 0, **{k: c[k] for k in ("first", "last", "dob", "license_no", "license_state", "relation")}})
        elif c["kind"] == "remove_driver":
            drivers = [d for d in drivers if d["id"] != c["driver_id"]]
        else:
            vehicles = [x for x in vehicles if x["id"] != c["vehicle_id"]]
            vehicles.append({"id": 0, "value_cents": rating.vehicle_value(c["year"], c["make"], c["model"])})
    return policy, drivers, vehicles


def review_page(request, sid, policy_id, error=""):
    draft = need_draft(sid, policy_id)
    with closing(db.connect()) as conn:
        policy, drivers, vehicles = load_state(conn, policy_id)
    before = policy["premium_cents"]
    ratio = rating.rate(*project(policy, drivers, vehicles, draft["changes"])) / rating.rate(policy, drivers, vehicles)
    return render(request, "review.html", policy=policy, draft=draft, before=before, after=round(before * ratio), error=error)


def save_draft(policy_id, draft, session_id):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    audit_sql = (
        "INSERT INTO audit_log (ts, session_id, table_name, row_id, action, before_json, after_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)"
    )
    with closing(db.connect()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")

        def audit(table, row_id, action, before, after):
            conn.execute(
                audit_sql,
                (now, session_id, table, str(row_id), action,
                 json.dumps(before) if before else None, json.dumps(after) if after else None),
            )

        def row(table, row_id):
            found = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()
            return dict(found) if found else None

        policy_before, drivers_before, vehicles_before = load_state(conn, policy_id)
        for c in sorted(draft["changes"], key=lambda c: SAVE_ORDER[c["kind"]]):
            if c["kind"] == "address":
                conn.execute(
                    "UPDATE policies SET garaging_street = ?, garaging_city = ?, garaging_state = ?, garaging_zip = ? "
                    "WHERE id = ?",
                    (c["street"], c["city"], c["state"], c["zip"], policy_id),
                )
            elif c["kind"] == "add_driver":
                cur = conn.execute(
                    "INSERT INTO drivers (policy_id, first, last, dob, license_no, license_state, relation) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (policy_id, c["first"], c["last"], c["dob"], c["license_no"], c["license_state"], c["relation"]),
                )
                audit("drivers", cur.lastrowid, "insert", None, row("drivers", cur.lastrowid))
            elif c["kind"] == "remove_driver":
                old = row("drivers", c["driver_id"])
                if old and old["policy_id"] == policy_id:
                    conn.execute("DELETE FROM drivers WHERE id = ?", (old["id"],))
                    audit("drivers", old["id"], "delete", old, None)
            else:
                old = row("vehicles", c["vehicle_id"])
                if old and old["policy_id"] == policy_id:
                    conn.execute("DELETE FROM vehicles WHERE id = ?", (old["id"],))
                    audit("vehicles", old["id"], "delete", old, None)
                cur = conn.execute(
                    "INSERT INTO vehicles (policy_id, vin, year, make, model, value_cents) VALUES (?, ?, ?, ?, ?, ?)",
                    (policy_id, c["vin"], c["year"], c["make"], c["model"],
                     rating.vehicle_value(c["year"], c["make"], c["model"])),
                )
                audit("vehicles", cur.lastrowid, "insert", None, row("vehicles", cur.lastrowid))

        policy_now, drivers_now, vehicles_now = load_state(conn, policy_id)
        before = policy_before["premium_cents"]
        after = round(before * rating.rate(policy_now, drivers_now, vehicles_now)
                      / rating.rate(policy_before, drivers_before, vehicles_before))
        conn.execute("UPDATE policies SET premium_cents = ? WHERE id = ?", (after, policy_id))
        audit("policies", policy_id, "update", policy_before, row("policies", policy_id))

        kinds = {c["kind"] for c in draft["changes"]}
        number = conn.execute(
            "SELECT COALESCE(MAX(CAST(SUBSTR(id, 5) AS INTEGER)), 1000) + 1 FROM endorsements"
        ).fetchone()[0]
        endorsement = {
            "id": f"END-{number}",
            "policy_id": policy_id,
            "type": kinds.pop() if len(kinds) == 1 else "combined",
            "effective_date": draft["effective_date"],
            "created_at": now,
            "premium_before": before,
            "premium_after": after,
        }
        conn.execute(
            "INSERT INTO endorsements (id, policy_id, type, effective_date, created_at, premium_before, premium_after) "
            "VALUES (:id, :policy_id, :type, :effective_date, :created_at, :premium_before, :premium_after)",
            endorsement,
        )
        audit("endorsements", endorsement["id"], "insert", None, endorsement)
    return endorsement


def form_page(request, policy, kind, values, error, target_id="", target_text=""):
    return render(
        request, "change_form.html", policy=policy, kind=kind, fields=FORMS[kind], values=values, error=error,
        target_id=target_id, target_text=target_text, title=f"Endorsement - {TITLES[kind]}", tab=TAB_OF[kind],
    )


@app.get("/policies")
def policies(request: Request, sid: SessionId, q: str = ""):
    like = f"%{q.strip()}%"
    with closing(db.connect()) as conn:
        rows = conn.execute(
            "SELECT * FROM policies WHERE id LIKE ? OR insured_name LIKE ? OR insured_email LIKE ? ORDER BY id",
            (like, like, like),
        ).fetchall()
    rows = faults.search_rows(q, rows)
    return render(request, "policies.html", q=q, rows=rows)


@app.get("/policy/{policy_id}")
def policy_page(request: Request, sid: SessionId, policy_id: str, tab: str = "summary"):
    with closing(db.connect()) as conn:
        policy, drivers, vehicles = load_state(conn, policy_id)
        endorsements = conn.execute(
            "SELECT * FROM endorsements WHERE policy_id = ? ORDER BY created_at DESC, id DESC", (policy_id,)
        ).fetchall()
    if tab not in TABS:
        tab = "summary"
    address_values = {"ga_s1": policy["garaging_street"], "ga_c2": policy["garaging_city"],
                      "ga_st3": policy["garaging_state"], "ga_z4": policy["garaging_zip"]}
    return render(
        request, "policy.html", policy=policy, tab=tab, tabs=TABS, drivers=drivers, vehicles=vehicles,
        endorsements=endorsements, draft=get_draft(sid, policy_id), forms=FORMS, address_values=address_values,
    )


@app.post("/policy/{policy_id}/start")
def start(sid: SessionId, policy_id: str, tab: Annotated[str, Form()] = "summary"):
    with closing(db.connect()) as conn:
        load_state(conn, policy_id)
    if get_draft(sid, policy_id) is None:
        SESSIONS[sid]["draft"] = {"policy_id": policy_id, "effective_date": "", "changes": []}
    return RedirectResponse(f"/policy/{policy_id}?tab={tab}", status_code=303)


@app.post("/policy/{policy_id}/cancel")
def cancel(sid: SessionId, policy_id: str):
    SESSIONS[sid].pop("draft", None)
    return RedirectResponse(f"/policy/{policy_id}", status_code=303)


@app.post("/policy/{policy_id}/driver/{driver_id}/remove")
def remove_form(request: Request, sid: SessionId, policy_id: str, driver_id: int):
    need_draft(sid, policy_id)
    with closing(db.connect()) as conn:
        policy, drivers, _ = load_state(conn, policy_id)
    old = next((d for d in drivers if d["id"] == driver_id), None)
    if old is None:
        raise HTTPException(status_code=404, detail="Driver not found")
    text = f"Remove driver {old['first']} {old['last']} (license {old['license_no']})?"
    return form_page(request, policy, "remove_driver", {}, "", str(driver_id), text)


@app.post("/policy/{policy_id}/vehicle/{vehicle_id}/replace")
def replace_form(request: Request, sid: SessionId, policy_id: str, vehicle_id: int):
    need_draft(sid, policy_id)
    with closing(db.connect()) as conn:
        policy, _, vehicles = load_state(conn, policy_id)
    old = next((x for x in vehicles if x["id"] == vehicle_id), None)
    if old is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    text = f"Replace vehicle {old['year']} {old['make']} {old['model']} (VIN {old['vin']})"
    return form_page(request, policy, "replace_vehicle", {}, "", str(vehicle_id), text)


@app.post("/policy/{policy_id}/stage/{kind}")
async def stage(request: Request, sid: SessionId, policy_id: str, kind: str):
    if kind not in FORMS:
        raise HTTPException(status_code=404)
    draft = need_draft(sid, policy_id)
    values = {k: str(v) for k, v in (await request.form()).items()}
    with closing(db.connect()) as conn:
        policy, drivers, vehicles = load_state(conn, policy_id)
    target = values.get("target_id", "")
    effective = values.get("end_eff_dt", "").strip()
    change, error = parse_change(kind, values, policy, drivers, vehicles)
    if not error and not effective:
        error = "ERR 0x0E: all fields are required"
    elif not error and not is_iso_date(effective):
        error = "ERR 0x1C: Effective Date must be YYYY-MM-DD"
    elif not error and draft["effective_date"] and draft["effective_date"] != effective:
        error = f"ERR 0x2D: Effective Date must match the staged changes ({draft['effective_date']})"
    if error:
        return form_page(request, policy, kind, values, error, target)
    key = {"remove_driver": "driver_id", "replace_vehicle": "vehicle_id"}.get(kind)
    draft["changes"] = [
        c for c in draft["changes"]
        if c["kind"] != kind or (key and c[key] != change[key]) or kind == "add_driver"
    ]
    draft["changes"].append(change)
    draft["effective_date"] = effective
    return review_page(request, sid, policy_id)


@app.get("/policy/{policy_id}/review")
def review(request: Request, sid: SessionId, policy_id: str):
    return review_page(request, sid, policy_id)


@app.post("/policy/{policy_id}/save")
def save(request: Request, sid: SessionId, policy_id: str):
    draft = need_draft(sid, policy_id)
    if not draft["changes"]:
        return RedirectResponse(f"/policy/{policy_id}", status_code=303)
    endorsement = save_draft(policy_id, draft, sid)
    error = faults.save_error(request)
    if error:
        return review_page(request, sid, policy_id, error)
    SESSIONS[sid].pop("draft", None)
    with closing(db.connect()) as conn:
        policy, _, _ = load_state(conn, policy_id)
    return render(request, "saved.html", policy=policy, endorsement=endorsement)
