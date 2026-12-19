"""C3 · Fault hooks. panel/app.py calls these at fixed points; lane L2 fills in the bodies.
Signatures are frozen. With no faults active every hook is a no-op."""
from fastapi import APIRouter, Request

FAULTS = ("slow", "popup", "timeout", "false_fail", "stale")

router = APIRouter()


def set_active(faults, seed=0, db_path=None):
    """Turn on `faults` for the panel whose DB is db_path (default PANEL_DB). Used by evals/run.py and Fault lab."""


def active(db_path=None):
    return []


async def middleware(request: Request, call_next):
    """slow: may delay the response."""
    return await call_next(request)


def popup_html(request: Request, page: str) -> str:
    """popup: HTML for a modal over template `page`, or "" for none."""
    return ""


def session_dies(request: Request) -> bool:
    """timeout: True means the session dies now; app drops it and redirects to /login."""
    return False


def save_error(request: Request) -> str:
    """false_fail: called after a Save committed. Non-empty means show this error instead of the
    confirmation and keep the draft, so pressing Save again writes again."""
    return ""


def search_rows(q: str, rows: list) -> list:
    """stale: may return the previous search's rows instead of the fresh ones."""
    return rows
