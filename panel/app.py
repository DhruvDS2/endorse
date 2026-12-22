import calendar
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
UW_VEHICLE_LIMIT = 8_000_000

SESSIONS = {}


def money(cents):
    return f"${cents / 100:,.2f}"


def signed(cents):
    return ("+" if cents > 0 else "-" if cents < 0 else "") + money(abs(cents))


@asynccontextmanager
async def lifespan(app):
    if not Path(db.db_path()).exists():
        db.reset()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.middleware("http")(faults.middleware)
app.include_router(faults.router)
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
templates.env.filters["money"] = money
templates.env.filters["signed"] = signed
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


START_FIELDS = [("Effective Date", "pc_eff"), ("Approval Code", "pc_apv"), ("Description", "pc_dsc")]
FORMS = {
    "address": [("Street", "ga_s1"), ("City", "ga_c2"), ("State", "ga_st3"), ("ZIP", "ga_z4")],
    "mailing_address": [("Street", "ml_s1"), ("City", "ml_c2"), ("State", "ml_st3"), ("ZIP", "ml_z4")],
    "add_driver": [
        ("First Name", "dr_fn"),
        ("Last Name", "dr_ln"),
        ("Suffix", "dr_sx"),
        ("Date of Birth", "dr_dob"),
        ("License Number", "dr_lic"),
        ("License State", "dr_ls"),
        ("Relation", "dr_rel"),
    ],
    "remove_driver": [],
    "name_correction": [("First Name", "nc_fn"), ("Last Name", "nc_ln"), ("Suffix", "nc_sx")],
    "replace_vehicle": [
        ("New VIN", "vh_vin"), ("Year", "vh_yr"), ("Make", "vh_mk"), ("Model", "vh_md"), ("Bill of Sale", "vh_bos"),
    ],
}
BUTTONS = {
    "address": "Update Address",
    "mailing_address": "Update Mailing Address",
    "add_driver": "Add Driver",
    "name_correction": "Update Name",
    "replace_vehicle": "Replace Vehicle",
}
TITLES = {"name_correction": "Correct Name", "replace_vehicle": "Replace Vehicle"}
TAB_OF = {"address": "address", "mailing_address": "address", "add_driver": "drivers", "remove_driver": "drivers",
          "name_correction": "drivers", "replace_vehicle": "vehicles"}
BIND_ORDER = {"address": 0, "mailing_address": 0, "add_driver": 1, "remove_driver": 1, "name_correction": 1,
              "replace_vehicle": 2}
RATING_KINDS = {"address", "add_driver", "remove_driver", "replace_vehicle"}
ADDRESS_PARTS = (("Street", "street"), ("City", "city"), ("State", "state"), ("ZIP", "zip"))


def today():
    value = os.environ.get("PANEL_TODAY")
    return date.fromisoformat(value) if value else date.today()


def is_iso_date(text):
    try:
        return date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


def full_name(driver):
    return " ".join(part for part in (driver["first"], driver["last"], driver.get("suffix", "")) if part)


def term(policy):
    start = date.fromisoformat(policy["term_start"] or policy["effective_date"])
    if policy["term_end"]:
        return start, date.fromisoformat(policy["term_end"])
    month = start.month + 6
    year, month = start.year + (month - 1) // 12, (month - 1) % 12 + 1
    return start, date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def prorate(change_cents, effective, policy):
    start, end = term(policy)
    return round(change_cents * (end - date.fromisoformat(effective)).days / (end - start).days)


def load_state(conn, policy_id):
    policy = conn.execute("SELECT * FROM policies WHERE id = ?", (policy_id,)).fetchone()
    if policy is None:
        raise HTTPException(status_code=404, detail="Policy not found")
    drivers = conn.execute("SELECT * FROM drivers WHERE policy_id = ? ORDER BY id", (policy_id,)).fetchall()
    vehicles = conn.execute("SELECT * FROM vehicles WHERE policy_id = ? ORDER BY id", (policy_id,)).fetchall()
    return dict(policy), [dict(d) for d in drivers], [dict(v) for v in vehicles]


def later_endorsements(conn, policy_id, effective):
    rows = conn.execute(
        "SELECT * FROM endorsements WHERE policy_id = ? AND status = 'bound' AND effective_date > ? "
        "ORDER BY effective_date, id",
        (policy_id, effective),
    ).fetchall()
    return [dict(r) for r in rows]


def next_endorsement_id(conn):
    number = conn.execute(
        "SELECT COALESCE(MAX(CAST(SUBSTR(id, 5) AS INTEGER)), 1000) + 1 FROM endorsements"
    ).fetchone()[0]
    return f"END-{number}"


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


def address_error(new):
    if not all(new.values()):
        return "ERR 0x0E: all fields are required"
    if not re.fullmatch(r"[A-Z]{2}", new["state"]):
        return "ERR 0x1A: State must be 2 letters"
    if not re.fullmatch(r"\d{5}", new["zip"]):
        return "ERR 0x1B: ZIP must be 5 digits"
    return ""


def parse_change(kind, values, policy, drivers, vehicles):
    """Returns (change, error). change carries the staged data plus display lines."""
    v = lambda name: values.get(name, "").strip()
    target = v("target_id")
    if kind in ("address", "mailing_address"):
        prefix, column, label = ("ga", "garaging", "") if kind == "address" else ("ml", "mailing", "Mailing ")
        new = {"street": v(f"{prefix}_s1"), "city": v(f"{prefix}_c2"), "state": v(f"{prefix}_st3").upper(),
               "zip": v(f"{prefix}_z4")}
        error = address_error(new)
        if error:
            return None, error
        lines = [(label + name, policy[f"{column}_{key}"], new[key]) for name, key in ADDRESS_PARTS]
        return {"kind": kind, **new, "lines": lines}, ""
    if kind == "add_driver":
        new = {
            "first": v("dr_fn"),
            "last": v("dr_ln"),
            "suffix": v("dr_sx"),
            "dob": v("dr_dob"),
            "license_no": v("dr_lic"),
            "license_state": v("dr_ls").upper(),
            "relation": v("dr_rel"),
        }
        if not all(value for key, value in new.items() if key != "suffix"):
            return None, "ERR 0x0E: all fields are required"
        if not is_iso_date(new["dob"]):
            return None, "ERR 0x1C: Date of Birth must be YYYY-MM-DD"
        if not re.fullmatch(r"[A-Z]{2}", new["license_state"]):
            return None, "ERR 0x1A: License State must be 2 letters"
        if new["relation"] not in ("self", "spouse", "child", "other"):
            return None, "ERR 0x1F: invalid Relation"
        text = f"{full_name(new)}, DOB {new['dob']}, {new['relation']}"
        return {"kind": kind, **new, "lines": [("Add Driver", "", text)]}, ""
    if kind in ("remove_driver", "name_correction"):
        old = next((d for d in drivers if str(d["id"]) == target), None)
        if old is None:
            return None, "ERR 0x30: driver not found"
        if kind == "remove_driver":
            text = f"{full_name(old)}, DOB {old['dob']}"
            return {"kind": kind, "driver_id": old["id"], "lines": [("Remove Driver", text, "(removed)")]}, ""
        new = {"first": v("nc_fn"), "last": v("nc_ln"), "suffix": v("nc_sx")}
        if not new["first"] or not new["last"]:
            return None, "ERR 0x0E: First Name and Last Name are required"
        return {"kind": kind, "driver_id": old["id"], **new,
                "lines": [("Driver Name", full_name(old), full_name(new))]}, ""
    old = next((x for x in vehicles if str(x["id"]) == target), None)
    if old is None:
        return None, "ERR 0x35: vehicle not found"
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
    """The rated state after the job. Non-rating changes touch nothing rate() reads, so they're skipped."""
    policy, drivers, vehicles = dict(policy), list(drivers), list(vehicles)
    for c in sorted(changes, key=lambda c: BIND_ORDER[c["kind"]]):
        if c["kind"] == "address":
            policy.update(garaging_street=c["street"], garaging_city=c["city"], garaging_state=c["state"],
                          garaging_zip=c["zip"])
        elif c["kind"] == "add_driver":
            drivers.append({"id": 0, "dob": c["dob"]})
        elif c["kind"] == "remove_driver":
            drivers = [d for d in drivers if d["id"] != c["driver_id"]]
        elif c["kind"] == "replace_vehicle":
            vehicles = [x for x in vehicles if x["id"] != c["vehicle_id"]]
            vehicles.append({"id": 0, "value_cents": rating.vehicle_value(c["year"], c["make"], c["model"])})
    return policy, drivers, vehicles


def uw_referrals(changes, effective):
    reasons = []
    for c in changes:
        if c["kind"] == "replace_vehicle":
            value = rating.vehicle_value(c["year"], c["make"], c["model"])
            if value > UW_VEHICLE_LIMIT:
                reasons.append(f"{c['year']} {c['make']} {c['model']} value {money(value)} is over "
                               f"{money(UW_VEHICLE_LIMIT)}")
        elif c["kind"] == "add_driver" and rating.age_on(c["dob"], effective) < 18:
            reasons.append(f"driver {full_name(c)} is under 18 on the effective date")
    return reasons


def price(policy, drivers, vehicles, draft):
    """What Bind & Issue will do with this job, given the policy as it is now."""
    changes, effective = draft["changes"], draft["effective_date"]
    before = policy["premium_cents"]
    old_rate = rating.rate(policy, drivers, vehicles)
    new_rate = rating.rate(*project(policy, drivers, vehicles, changes))
    is_rating = any(c["kind"] in RATING_KINDS for c in changes)
    referrals = uw_referrals(changes, effective)
    after = round(before * new_rate / old_rate) if is_rating and not referrals else before
    start, end = term(policy)
    return {
        "before": before,
        "after": after,
        "delta": prorate(after - before, effective, policy),
        "is_rating": is_rating,
        "rates": (new_rate, old_rate),
        "referrals": referrals,
        "missing": [c for c in changes if c["kind"] == "replace_vehicle" and not c["document"]],
        "term_start": start.isoformat(),
        "term_end": end.isoformat(),
        "days_left": (end - date.fromisoformat(effective)).days,
        "term_days": (end - start).days,
    }


def endorsement_row(endorsement_id, policy_id, draft, quote, now):
    kinds = {c["kind"] for c in draft["changes"]}
    return {
        "id": endorsement_id,
        "policy_id": policy_id,
        "type": kinds.pop() if len(kinds) == 1 else "combined",
        "effective_date": draft["effective_date"],
        "created_at": now,
        "premium_before": quote["before"],
        "premium_after": quote["after"],
        "status": "pending_uw" if quote["referrals"] else "bound",
        "prorated_delta_cents": quote["delta"],
        "is_rating": int(quote["is_rating"]),
    }


def bind_job(policy_id, draft, session_id, resolve):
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

        policy, drivers, vehicles = load_state(conn, policy_id)
        quote = price(policy, drivers, vehicles, draft)
        endorsement = endorsement_row(next_endorsement_id(conn), policy_id, draft, quote, now)
        if not quote["referrals"]:
            new_policy = {**policy, "premium_cents": quote["after"]}
            for c in sorted(draft["changes"], key=lambda c: BIND_ORDER[c["kind"]]):
                kind = c["kind"]
                if kind in ("address", "mailing_address"):
                    column = "garaging" if kind == "address" else "mailing"
                    new_policy.update({f"{column}_{key}": c[key] for _, key in ADDRESS_PARTS})
                elif kind == "add_driver":
                    cur = conn.execute(
                        "INSERT INTO drivers (policy_id, first, last, suffix, dob, license_no, license_state, relation) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (policy_id, c["first"], c["last"], c["suffix"], c["dob"], c["license_no"],
                         c["license_state"], c["relation"]),
                    )
                    audit("drivers", cur.lastrowid, "insert", None, row("drivers", cur.lastrowid))
                elif kind == "remove_driver":
                    old = row("drivers", c["driver_id"])
                    if old and old["policy_id"] == policy_id:
                        conn.execute("DELETE FROM drivers WHERE id = ?", (old["id"],))
                        audit("drivers", old["id"], "delete", old, None)
                elif kind == "name_correction":
                    old = row("drivers", c["driver_id"])
                    if old and old["policy_id"] == policy_id and (old["first"], old["last"], old["suffix"]) != (
                            c["first"], c["last"], c["suffix"]):
                        conn.execute("UPDATE drivers SET first = ?, last = ?, suffix = ? WHERE id = ?",
                                     (c["first"], c["last"], c["suffix"], old["id"]))
                        audit("drivers", old["id"], "update", old, row("drivers", old["id"]))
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

            if new_policy != policy:
                conn.execute(
                    "UPDATE policies SET garaging_street = ?, garaging_city = ?, garaging_state = ?, garaging_zip = ?, "
                    "mailing_street = ?, mailing_city = ?, mailing_state = ?, mailing_zip = ?, premium_cents = ? "
                    "WHERE id = ?",
                    (*(new_policy[f"{column}_{key}"] for column in ("garaging", "mailing") for _, key in ADDRESS_PARTS),
                     new_policy["premium_cents"], policy_id),
                )
                audit("policies", policy_id, "update", policy, row("policies", policy_id))

            if resolve:
                new_rate, old_rate = quote["rates"]
                for old in later_endorsements(conn, policy_id, draft["effective_date"]):
                    new = {**old, "premium_before": round(old["premium_before"] * new_rate / old_rate),
                           "premium_after": round(old["premium_after"] * new_rate / old_rate)}
                    if (new["premium_before"], new["premium_after"]) == (old["premium_before"], old["premium_after"]):
                        continue
                    new["prorated_delta_cents"] = prorate(new["premium_after"] - new["premium_before"],
                                                          old["effective_date"], policy)
                    conn.execute(
                        "UPDATE endorsements SET premium_before = ?, premium_after = ?, prorated_delta_cents = ? "
                        "WHERE id = ?",
                        (new["premium_before"], new["premium_after"], new["prorated_delta_cents"], old["id"]),
                    )
                    audit("endorsements", old["id"], "update", old, new)

        conn.execute(
            "INSERT INTO endorsements (id, policy_id, type, effective_date, created_at, premium_before, premium_after, "
            "status, prorated_delta_cents, is_rating) VALUES (:id, :policy_id, :type, :effective_date, :created_at, "
            ":premium_before, :premium_after, :status, :prorated_delta_cents, :is_rating)",
            endorsement,
        )
        audit("endorsements", endorsement["id"], "insert", None, endorsement)

    folder = Path(db.db_path()).parent / "documents"
    for c in draft["changes"]:
        if c["kind"] == "replace_vehicle":
            folder.mkdir(exist_ok=True)
            name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(c["document"]["name"]).name)
            (folder / f"{endorsement['id']}-{name}").write_bytes(c["document"]["data"])
    return endorsement, quote


def policy_view(request, sid, policy_id, tab, error="", values=None, page=1):
    with closing(db.connect()) as conn:
        policy, drivers, vehicles = load_state(conn, policy_id)
        endorsements = conn.execute(
            "SELECT * FROM endorsements WHERE policy_id = ? ORDER BY created_at DESC, id DESC", (policy_id,)
        ).fetchall()
    if tab not in TABS:
        tab = "summary"
    size = faults.drivers_per_page(request)
    pager = None
    if size and len(drivers) > size:
        pages = -(-len(drivers) // size)
        page = min(max(page, 1), pages)
        pager = {"page": page, "pages": pages, "first": (page - 1) * size + 1,
                 "last": min(page * size, len(drivers)), "total": len(drivers)}
        drivers = drivers[(page - 1) * size:page * size]
    current = {
        f"{prefix}_{field}": policy[f"{column}_{key}"]
        for prefix, column in (("ga", "garaging"), ("ml", "mailing"))
        for field, key in (("s1", "street"), ("c2", "city"), ("st3", "state"), ("z4", "zip"))
    }
    return render(
        request, "policy.html", policy=policy, tab=tab, tabs=TABS, drivers=drivers, vehicles=vehicles,
        endorsements=endorsements, draft=get_draft(sid, policy_id), forms=FORMS, buttons=BUTTONS,
        values={**current, **(values or {})}, error=error, term=term(policy), pager=pager,
    )


def form_page(request, policy, title, action, fields, button, tab, values=None, error="", hidden=None,
              target_text="", note=""):
    return render(
        request, "change_form.html", policy=policy, title=title, action=action, fields=fields, button=button,
        tab=tab, values=values or {}, error=error, hidden=hidden or {}, target_text=target_text, note=note,
    )


def start_page(request, policy, tab, values=None, error=""):
    note = "Dates are YYYY-MM-DD. A backdated change needs an Underwriting approval code (UW-nnnnn)."
    return form_page(request, policy, "Start Policy Change", f"/policy/{policy['id']}/start", START_FIELDS,
                     "Continue", tab, values, error, {"tab": tab}, note=note)


def change_page(request, policy, kind, target_id, target_text, values=None, error=""):
    return form_page(request, policy, f"Policy Change - {TITLES[kind]}", f"/policy/{policy['id']}/stage/{kind}",
                     FORMS[kind], BUTTONS[kind], TAB_OF[kind], values, error, {"target_id": target_id}, target_text)


def quote_page(request, sid, policy_id, error=""):
    draft = need_draft(sid, policy_id)
    with closing(db.connect()) as conn:
        policy, drivers, vehicles = load_state(conn, policy_id)
    quote = price(policy, drivers, vehicles, draft)
    return render(request, "review.html", policy=policy, draft=draft, quote=quote, error=error,
                  bind_label=faults.bind_label(request))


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
def policy_page(request: Request, sid: SessionId, policy_id: str, tab: str = "summary", page: int = 1):
    return policy_view(request, sid, policy_id, tab, page=page)


@app.get("/policy/{policy_id}/start")
def start_form(request: Request, sid: SessionId, policy_id: str, tab: str = "summary"):
    if get_draft(sid, policy_id):
        return RedirectResponse(f"/policy/{policy_id}?tab={tab}", status_code=303)
    with closing(db.connect()) as conn:
        policy, _, _ = load_state(conn, policy_id)
    return start_page(request, policy, tab)


@app.post("/policy/{policy_id}/start")
def start(
    request: Request,
    sid: SessionId,
    policy_id: str,
    tab: Annotated[str, Form()] = "summary",
    pc_eff: Annotated[str, Form()] = "",
    pc_apv: Annotated[str, Form()] = "",
    pc_dsc: Annotated[str, Form()] = "",
):
    with closing(db.connect()) as conn:
        policy, _, _ = load_state(conn, policy_id)
    effective, code = pc_eff.strip(), pc_apv.strip()
    error = ""
    if not effective:
        error = "ERR 0x0E: Effective Date is required"
    elif not is_iso_date(effective):
        error = "ERR 0x1C: Effective Date must be YYYY-MM-DD"
    elif (date.fromisoformat(effective) - today()).days > 30:
        error = "ERR 0x31: Effective date more than 30 days in the future"
    elif date.fromisoformat(effective) < today() and not re.fullmatch(r"UW-\d{5}", code):
        error = "ERR 0x32: Backdated change requires an approval code"
    if error:
        return start_page(request, policy, tab, {"pc_eff": pc_eff, "pc_apv": pc_apv, "pc_dsc": pc_dsc}, error)
    SESSIONS[sid]["draft"] = {"policy_id": policy_id, "effective_date": effective, "approval_code": code,
                              "description": pc_dsc.strip(), "changes": []}
    return RedirectResponse(f"/policy/{policy_id}?tab={tab}", status_code=303)


@app.post("/policy/{policy_id}/cancel")
def cancel(sid: SessionId, policy_id: str):
    SESSIONS[sid].pop("draft", None)
    return RedirectResponse(f"/policy/{policy_id}", status_code=303)


@app.post("/policy/{policy_id}/driver/{driver_id}/correct")
def correct_form(request: Request, sid: SessionId, policy_id: str, driver_id: int):
    need_draft(sid, policy_id)
    with closing(db.connect()) as conn:
        policy, drivers, _ = load_state(conn, policy_id)
    old = next((d for d in drivers if d["id"] == driver_id), None)
    if old is None:
        raise HTTPException(status_code=404, detail="Driver not found")
    text = f"Correct the name of driver {full_name(old)} (license {old['license_no']})"
    values = {"nc_fn": old["first"], "nc_ln": old["last"], "nc_sx": old["suffix"]}
    return change_page(request, policy, "name_correction", str(driver_id), text, values)


@app.post("/policy/{policy_id}/vehicle/{vehicle_id}/replace")
def replace_form(request: Request, sid: SessionId, policy_id: str, vehicle_id: int):
    need_draft(sid, policy_id)
    with closing(db.connect()) as conn:
        policy, _, vehicles = load_state(conn, policy_id)
    old = next((x for x in vehicles if x["id"] == vehicle_id), None)
    if old is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    text = f"Replace vehicle {old['year']} {old['make']} {old['model']} (VIN {old['vin']})"
    return change_page(request, policy, "replace_vehicle", str(vehicle_id), text)


@app.post("/policy/{policy_id}/stage/{kind}")
async def stage(request: Request, sid: SessionId, policy_id: str, kind: str):
    if kind not in FORMS:
        raise HTTPException(status_code=404)
    draft = need_draft(sid, policy_id)
    form = await request.form()
    values = {k: v for k, v in form.items() if isinstance(v, str)}
    with closing(db.connect()) as conn:
        policy, drivers, vehicles = load_state(conn, policy_id)
    change, error = parse_change(kind, values, policy, drivers, vehicles)
    if error and kind in TITLES:
        return change_page(request, policy, kind, values.get("target_id", ""), "", values, error)
    if error:
        return policy_view(request, sid, policy_id, TAB_OF[kind], error, values)
    if kind == "replace_vehicle":
        upload = form.get("vh_bos")
        data = b"" if upload is None or isinstance(upload, str) else await upload.read()
        change["document"] = {"name": upload.filename or "bill_of_sale", "data": data} if data else None
    key = {"remove_driver": "driver_id", "name_correction": "driver_id", "replace_vehicle": "vehicle_id"}.get(kind)
    draft["changes"] = [
        c for c in draft["changes"]
        if c["kind"] != kind or (key and c[key] != change[key]) or kind == "add_driver"
    ]
    draft["changes"].append(change)
    return RedirectResponse(f"/policy/{policy_id}?tab={TAB_OF[kind]}", status_code=303)


@app.get("/policy/{policy_id}/quote")
def quote_screen(request: Request, sid: SessionId, policy_id: str):
    if not need_draft(sid, policy_id)["changes"]:
        return RedirectResponse(f"/policy/{policy_id}", status_code=303)
    return quote_page(request, sid, policy_id)


def bind_page(request, sid, policy_id, resolve):
    draft = need_draft(sid, policy_id)
    if not draft["changes"]:
        return RedirectResponse(f"/policy/{policy_id}", status_code=303)
    with closing(db.connect()) as conn:
        policy, drivers, vehicles = load_state(conn, policy_id)
        quote = price(policy, drivers, vehicles, draft)
        later = later_endorsements(conn, policy_id, draft["effective_date"])
        next_id = next_endorsement_id(conn)
    if quote["missing"]:
        return quote_page(request, sid, policy_id, "ERR 0x41: Required document missing: bill of sale")
    if later and not resolve and not quote["referrals"]:
        return render(request, "conflict.html", policy=policy, draft=draft, later=later)
    if faults.bind_is_fake(request):
        SESSIONS[sid].pop("draft", None)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        endorsement = endorsement_row(next_id, policy_id, draft, quote, now)
        return render(request, "saved.html", policy=policy, endorsement=endorsement, quote=quote)
    endorsement, quote = bind_job(policy_id, draft, sid, resolve)
    error = faults.save_error(request)
    if error:
        return quote_page(request, sid, policy_id, error)
    SESSIONS[sid].pop("draft", None)
    return render(request, "saved.html", policy=policy, endorsement=endorsement, quote=quote)


@app.post("/policy/{policy_id}/bind")
def bind(request: Request, sid: SessionId, policy_id: str):
    return bind_page(request, sid, policy_id, resolve=False)


@app.post("/policy/{policy_id}/resolve")
def resolve_conflict(request: Request, sid: SessionId, policy_id: str):
    return bind_page(request, sid, policy_id, resolve=True)
