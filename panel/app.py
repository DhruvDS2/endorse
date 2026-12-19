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

from panel import db, faults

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


def address_draft(
    ga_s1: Annotated[str, Form()] = "",
    ga_c2: Annotated[str, Form()] = "",
    ga_st3: Annotated[str, Form()] = "",
    ga_z4: Annotated[str, Form()] = "",
    end_eff_dt: Annotated[str, Form()] = "",
) -> dict:
    return {
        "street": ga_s1.strip(),
        "city": ga_c2.strip(),
        "state": ga_st3.strip().upper(),
        "zip": ga_z4.strip(),
        "effective_date": end_eff_dt.strip(),
    }


Draft = Annotated[dict, Depends(address_draft)]


def check_draft(draft):
    if not all(draft.values()):
        return "ERR 0x0E: all fields are required"
    if not re.fullmatch(r"[A-Z]{2}", draft["state"]):
        return "ERR 0x1A: State must be 2 letters"
    if not re.fullmatch(r"\d{5}", draft["zip"]):
        return "ERR 0x1B: ZIP must be 5 digits"
    if not is_iso_date(draft["effective_date"]):
        return "ERR 0x1C: Effective Date must be YYYY-MM-DD"
    return ""


def is_iso_date(text):
    try:
        return date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


def load_policy(policy_id):
    with closing(db.connect()) as conn:
        policy = conn.execute("SELECT * FROM policies WHERE id = ?", (policy_id,)).fetchone()
    if policy is None:
        raise HTTPException(status_code=404, detail="Policy not found")
    return policy


def save_address(policy_id, draft, session_id):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    audit_sql = (
        "INSERT INTO audit_log (ts, session_id, table_name, row_id, action, before_json, after_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)"
    )
    with closing(db.connect()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        before = dict(conn.execute("SELECT * FROM policies WHERE id = ?", (policy_id,)).fetchone())
        conn.execute(
            "UPDATE policies SET garaging_street = ?, garaging_city = ?, garaging_state = ?, garaging_zip = ? "
            "WHERE id = ?",
            (draft["street"], draft["city"], draft["state"], draft["zip"], policy_id),
        )
        after = dict(conn.execute("SELECT * FROM policies WHERE id = ?", (policy_id,)).fetchone())
        number = conn.execute(
            "SELECT COALESCE(MAX(CAST(SUBSTR(id, 5) AS INTEGER)), 1000) + 1 FROM endorsements"
        ).fetchone()[0]
        endorsement = {
            "id": f"END-{number}",
            "policy_id": policy_id,
            "type": "address",
            "effective_date": draft["effective_date"],
            "created_at": now,
            "premium_before": before["premium_cents"],
            "premium_after": after["premium_cents"],
        }
        conn.execute(
            "INSERT INTO endorsements (id, policy_id, type, effective_date, created_at, premium_before, premium_after) "
            "VALUES (:id, :policy_id, :type, :effective_date, :created_at, :premium_before, :premium_after)",
            endorsement,
        )
        conn.execute(audit_sql, (now, session_id, "policies", policy_id, "update", json.dumps(before), json.dumps(after)))
        conn.execute(audit_sql, (now, session_id, "endorsements", endorsement["id"], "insert", None, json.dumps(endorsement)))
    return endorsement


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


@app.get("/policies")
def policies(request: Request, sid: SessionId, q: str = ""):
    like = f"%{q.strip()}%"
    with closing(db.connect()) as conn:
        rows = conn.execute(
            "SELECT * FROM policies WHERE id LIKE ? OR insured_name LIKE ? ORDER BY id", (like, like)
        ).fetchall()
    rows = faults.search_rows(q, rows)
    return render(request, "policies.html", q=q, rows=rows)


@app.get("/policy/{policy_id}")
def policy_page(request: Request, sid: SessionId, policy_id: str, tab: str = "summary"):
    policy = load_policy(policy_id)
    if tab not in TABS:
        tab = "summary"
    return render(request, "policy.html", policy=policy, tab=tab, tabs=TABS)


@app.post("/policy/{policy_id}/address/start")
def address_start(request: Request, sid: SessionId, policy_id: str):
    policy = load_policy(policy_id)
    draft = {
        "street": policy["garaging_street"],
        "city": policy["garaging_city"],
        "state": policy["garaging_state"],
        "zip": policy["garaging_zip"],
        "effective_date": "",
    }
    return render(request, "address_edit.html", policy=policy, draft=draft, error="")


@app.post("/policy/{policy_id}/address/review")
def address_review(request: Request, sid: SessionId, policy_id: str, draft: Draft):
    policy = load_policy(policy_id)
    error = check_draft(draft)
    if error:
        return render(request, "address_edit.html", policy=policy, draft=draft, error=error)
    return render(request, "address_review.html", policy=policy, draft=draft)


@app.post("/policy/{policy_id}/address/save")
def address_save(request: Request, sid: SessionId, policy_id: str, draft: Draft):
    policy = load_policy(policy_id)
    error = check_draft(draft)
    if error:
        return render(request, "address_edit.html", policy=policy, draft=draft, error=error)
    endorsement = save_address(policy_id, draft, sid)
    error = faults.save_error(request)
    if error:
        return render(request, "address_review.html", policy=policy, draft=draft, error=error)
    return render(request, "address_saved.html", policy=policy, endorsement=endorsement)
