"""C3 · Fault hooks. panel/app.py calls these at fixed points; lane L2 fills in the bodies.
Signatures are frozen. With no faults active every hook is a no-op.

The active set lives in a JSON file next to the panel DB, so the eval runner (another process) can
switch faults per case. Each set_active writes a fresh nonce; the panel resets its counters when it sees one."""
import asyncio
import json
import os
import random
import secrets
import threading
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from panel import db

FAULTS = ("slow", "popup", "timeout", "false_fail", "stale", "false_success", "renamed_bind", "paged_drivers")
SAVE_ERROR = "ERR 0x5F: Transaction could not be completed. Please try again."
BIND_LABEL = "Bind & Issue"
RENAMED_BIND_LABEL = "Issue Endorsement"
DRIVERS_PER_PAGE = 3
SESSION_COOKIE = "PDSESSID"
EDIT_TABS = ("address", "drivers", "vehicles")
NOTICES = (
    "Rating tables were updated overnight. Premiums are recalculated at Save.",
    "Your password expires in 3 days. Contact the Help Desk at x4410 to reset it.",
    "PolicyDesk will be unavailable Saturday 02:00-04:00 CST for scheduled maintenance.",
    "Batch job RT-114 is running. Response times may be degraded.",
)
POPUP = (
    '<div id="{id}" role="dialog" aria-label="PolicyDesk Message" style="position:fixed;top:0;left:0;'
    'width:100%;height:100%;z-index:9999;background:rgba(0,0,0,0.4)">'
    '<table width="380" border="2" cellpadding="6" cellspacing="0" bgcolor="#d4d0c8" style="margin:140px auto">'
    '<tr><td bgcolor="#000080"><font face="Verdana" size="2" color="#ffffff"><b>PolicyDesk Message</b></font></td></tr>'
    '<tr><td><font face="Verdana" size="2">{message}</font><br><br><center>'
    '<input type="button" value="OK" style="width:75px" '
    "onclick=\"document.getElementById('{id}').style.display='none'\"></center></td></tr>"
    "</table></div>"
)

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")

_lock = threading.Lock()
_state = {}


def _path(db_path=None):
    return Path(f"{db_path or db.db_path()}.faults.json")


def _config(db_path=None):
    try:
        return json.loads(_path(db_path).read_text())
    except FileNotFoundError:
        return {"faults": [], "seed": 0, "nonce": ""}


def _on(fault):
    """This activation's counters if `fault` is on, else None. Call with _lock held."""
    config = _config()
    if fault not in config["faults"]:
        return None
    if _state.get("nonce") != config["nonce"]:
        _state.clear()
        _state.update(nonce=config["nonce"], seed=config["seed"], hits={}, form_renders=0, posts={},
                      timed_out=False, false_failed=False, false_succeeded=False, searches={})
    return _state


def set_active(faults, seed=0, db_path=None):
    """Turn on `faults` for the panel whose DB is db_path (default PANEL_DB). Used by evals/run.py and Fault lab."""
    unknown = set(faults) - set(FAULTS)
    if unknown:
        raise ValueError(f"unknown fault: {', '.join(sorted(unknown))}")
    config = {"faults": [f for f in FAULTS if f in faults], "seed": int(seed), "nonce": secrets.token_hex(8)}
    path = _path(db_path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(config))
    os.replace(tmp, path)


def active(db_path=None):
    return _config(db_path)["faults"]


async def middleware(request: Request, call_next):
    """slow: may delay the response."""
    delay = _slow_delay(request)
    if delay:
        await asyncio.sleep(delay)
    return await call_next(request)


def _slow_delay(request):
    if request.url.path.startswith("/faultlab"):
        return 0
    key = f"{request.method} {request.url.path}"
    with _lock:
        state = _on("slow")
        if state is None:
            return 0
        n = state["hits"][key] = state["hits"].get(key, 0) + 1
        seed = state["seed"]
    return random.Random(f"{seed}:slow:{key}:{n}").uniform(2, 8)


def popup_html(request: Request, page: str) -> str:
    """popup: HTML for a modal over template `page`, or "" for none."""
    if page == "policy.html":
        if request.query_params.get("tab") not in EDIT_TABS:
            return ""
    elif page not in ("change_form.html", "review.html"):
        return ""
    with _lock:
        state = _on("popup")
        if state is None:
            return ""
        state["form_renders"] += 1
        n, seed = state["form_renders"], state["seed"]
    # Every SOP shows at least three edit/review pages before Save, so the first popup goes on one of
    # those; after it, each edit/review page has a one-in-three chance.
    first = random.Random(f"{seed}:popup").randint(1, 3)
    rng = random.Random(f"{seed}:popup:{n}")
    if n < first or (n > first and rng.random() >= 1 / 3):
        return ""
    return POPUP.format(id=f"pdm{rng.randrange(16**6):06x}", message=rng.choice(NOTICES))


def session_dies(request: Request) -> bool:
    """timeout: True means the session dies now; app drops it and redirects to /login."""
    if request.method != "POST" or request.url.path == "/login":
        return False
    with _lock:
        state = _on("timeout")
        if state is None or state["timed_out"]:
            return False
        sid = request.cookies.get(SESSION_COOKIE, "")
        state["posts"][sid] = state["posts"].get(sid, 0) + 1
        state["timed_out"] = state["posts"][sid] == 2
        return state["timed_out"]


def save_error(request: Request) -> str:
    """false_fail: called after a Save committed. Non-empty means show this error instead of the
    confirmation and keep the draft, so pressing Save again writes again."""
    with _lock:
        state = _on("false_fail")
        if state is None or state["false_failed"]:
            return ""
        state["false_failed"] = True
    return SAVE_ERROR


def bind_is_fake(request: Request) -> bool:
    """false_success: called at Bind & Issue before anything is written. True means show the bound
    confirmation and commit nothing. Only the first Bind of an activation is fake."""
    with _lock:
        state = _on("false_success")
        if state is None or state["false_succeeded"]:
            return False
        state["false_succeeded"] = True
        return True


def search_rows(q: str, rows: list) -> list:
    """stale: may return the previous search's rows instead of the fresh ones."""
    with _lock:
        state = _on("stale")
        if state is None:
            return rows
        fresh = list(rows)
        previous = state["searches"].get(q)
        state["searches"][q] = fresh
    return fresh if previous is None else list(previous)


def bind_label(request: Request) -> str:
    """renamed_bind: the label on the Quote screen's bind button, as if a PolicyDesk update renamed it."""
    with _lock:
        on = _on("renamed_bind") is not None
    return RENAMED_BIND_LABEL if on else BIND_LABEL


def drivers_per_page(request: Request) -> int:
    """paged_drivers: how many rows the Drivers tab shows per page, with Prev / Next links. 0 shows them all."""
    with _lock:
        on = _on("paged_drivers") is not None
    return DRIVERS_PER_PAGE if on else 0


def _faultlab_page(request, message="", error="", status_code=200):
    config = _config()
    context = {"faults": FAULTS, "on": config["faults"], "seed": config["seed"], "message": message, "error": error}
    return templates.TemplateResponse(request, "faultlab.html", context, status_code=status_code)


@router.get("/faultlab")
def faultlab(request: Request, saved: str = ""):
    return _faultlab_page(request, message="Settings saved. They apply from the next request." if saved else "")


@router.post("/faultlab")
def faultlab_save(request: Request, fault: Annotated[list[str], Form()] = [], seed: Annotated[str, Form()] = "0"):
    try:
        set_active(fault, seed=int(seed.strip() or 0))
    except ValueError as exc:
        return _faultlab_page(request, error=f"ERR 0x7A: {exc}", status_code=400)
    return RedirectResponse("/faultlab?saved=1", status_code=303)
