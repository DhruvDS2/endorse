import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ValidationError

from api.ledger import build_ledger
from contracts.change_request import ChangeRequest
from contracts.trace import TraceEvent

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
CASES_DIR = ROOT / "data" / "cases"
RESULTS_DIR = ROOT / "results"
DB_PATH = ROOT / "data" / "endorse.db"
INTAKE_ROOT = ROOT / "data" / "runs" / "intake"
SEED_PATH = ROOT / "data" / "seed" / "policies.json"

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
TITLES = {
    "address": "Address change",
    "add_driver": "Add driver",
    "remove_driver": "Remove driver",
    "replace_vehicle": "Replace vehicle",
    "mailing_address": "Mailing address change",
    "name_correction": "Name correction",
}
TOP_FIELDS = ("policy_id", "requester_email", "effective_date")

app = FastAPI(title="Endorse API")


def bar():
    return float(os.environ.get("CONFIDENCE_BAR", "0.85"))


def intake_dir():
    if os.environ.get("ENDORSE_INTAKE_DIR"):
        return Path(os.environ["ENDORSE_INTAKE_DIR"])
    if not INTAKE_ROOT.is_dir():
        return None
    folders = sorted(p for p in INTAKE_ROOT.iterdir() if p.is_dir())
    return folders[-1] if folders else None


def case_dir(case_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", case_id) or not (CASES_DIR / case_id).is_dir():
        raise HTTPException(404, "no such case")
    return CASES_DIR / case_id


def read_json(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None


def list_runs():
    runs = []
    for path in RESULTS_DIR.glob("*.json") if RESULTS_DIR.is_dir() else []:
        data = read_json(path)
        if not data or "config" not in data:
            continue
        cfg, agg = data["config"], data.get("aggregates", {}).get("overall", {})
        runs.append({
            "id": cfg["run_id"],
            "agent": cfg.get("agent", ""),
            "model": cfg.get("model", ""),
            "faults": cfg.get("faults", []),
            "created": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
            "accuracy": {"accurate": agg.get("accurate", 0), "runs": agg.get("runs", 0)},
        })
    return sorted(runs, key=lambda r: r["created"], reverse=True)


def load_run(run_id):
    if run_id is None:
        runs = list_runs()
        if not runs:
            return None
        run_id = runs[0]["id"]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
        raise HTTPException(404, "no such run")
    return read_json(RESULTS_DIR / f"{run_id}.json")


def run_row(run, case_id):
    if not run:
        return None
    rows = [r for r in run["runs"] if r["case_id"] == case_id]
    return next((r for r in rows if r.get("fault") == "none"), rows[0] if rows else None)


def load_request(case_id, run):
    folders = []
    if run:
        requests = run["config"].get("requests")
        if requests:
            folders.append(ROOT / requests)
        folders.append(ROOT / "data" / "runs" / run["config"]["run_id"] / "requests")
    folders.append(intake_dir())
    for folder in folders:
        if folder and (folder / f"{case_id}.json").is_file():
            try:
                request = ChangeRequest.model_validate_json((folder / f"{case_id}.json").read_text())
            except ValidationError:
                continue
            if request.changes:
                return request
    return None


def parse_email(case_id):
    raw = (case_dir(case_id) / "email.txt").read_text()
    head, _, body = raw.partition("\n\n")
    headers = {}
    for line in head.splitlines():
        key, _, value = line.partition(":")
        headers[key.strip().lower()] = value.strip()
    return {
        "from": headers.get("from", ""),
        "to": headers.get("to", ""),
        "date": headers.get("date", ""),
        "subject": headers.get("subject", ""),
        "body": body.strip(),
    }


def list_attachments(case_id):
    folder = case_dir(case_id) / "attachments"
    if not folder.is_dir():
        return []
    return [
        {"name": p.name, "kind": "image" if p.suffix.lower() in IMAGE_EXT else p.suffix.lstrip(".").lower() or "file"}
        for p in sorted(folder.iterdir()) if p.is_file()
    ]


def low_fields(request):
    if not request:
        return []
    low = [p for p, c in request.confidence.items() if c < bar()]
    return sorted(set(low + list(request.missing)))


def title_of(request, meta):
    if request:
        first, *rest = [TITLES.get(c.type, c.type.replace("_", " ").capitalize()) for c in request.changes]
        return " + ".join([first, *(t.lower() for t in rest)])
    sop = (meta or {}).get("sop", "")
    return sop.replace("_", " ").capitalize() if sop else "Policy change"


FIELD_NAMES = {"first": "first name", "last": "last name", "license_no": "license #", "dob": "DOB", "zip": "ZIP"}
KIND_TITLES = {
    "observe": "Observe", "decide": "Decide", "act": "Action", "verify": "Check",
    "recover": "Recovered", "escalate": "Paused for review", "done": "Done",
}


def intake_entry(request, email_date):
    found = len(request.changes)
    if low_fields(request):
        parts = []
        for path in low_fields(request):
            key = path.split(".")[-1]
            name = FIELD_NAMES.get(key, key.replace("_", " "))
            conf = request.confidence.get(path)
            parts.append(f"{name} at {conf:.2f} confidence" if conf is not None else f"{name} missing")
        detail = ", ".join(parts)
    else:
        detail = f"all fields \u2265 {bar():g}"
    found_text = f"{found} {'change' if found == 1 else 'changes'} found"
    match = re.search(r"\b(\d{1,2}):(\d{2})(?::(\d{2}))?", email_date)
    time = f"{int(match[1]):02d}:{match[2]}:{match[3] or '00'}" if match else ""
    return {
        "time": time, "kind": "intake", "title": "Intake", "ok": True,
        "summary": f"{found_text} \u00b7 {detail}",
        "tone": "needs-review" if low_fields(request) else "ok",
    }


def build_timeline(request, events, email_date):
    entries = [intake_entry(request, email_date)] if request else []
    for e in events:
        entries.append({
            "time": e["ts"][11:19], "kind": e["kind"], "title": KIND_TITLES[e["kind"]], "ok": e["ok"],
            "summary": " \u2192 ".join(x for x in (e["input_summary"], e["output"]) if x), "tone": e["kind"],
        })
    return entries


def connect():
    db = sqlite3.connect(DB_PATH)
    db.execute(
        "CREATE TABLE IF NOT EXISTS reviews (id INTEGER PRIMARY KEY, case_id TEXT, action TEXT, "
        "state TEXT, fields TEXT, note TEXT, ts TEXT)"
    )
    return db


def review_state(case_id):
    with closing(connect()) as db:
        row = db.execute(
            "SELECT action, state, fields, note, ts FROM reviews WHERE case_id = ? ORDER BY id DESC LIMIT 1",
            (case_id,),
        ).fetchone()
    if not row:
        return None
    return {"action": row[0], "state": row[1], "fields": json.loads(row[2]), "note": row[3], "ts": row[4]}


def customers():
    return {p["id"]: p["insured_name"] for p in read_json(SEED_PATH) or []}


def status_of(row, request, review):
    if review and review["state"] == "rejected":
        return "rejected"
    if row:
        if row["status"] in ("error", "crash", "timeout"):
            return "failed"
        if row["status"] == "escalated":
            return "escalated" if review else "review"
        return "done" if row["status"] == "done" else "failed"
    if review:
        return "waiting for agent"
    if request and low_fields(request):
        return "review"
    return "not run"


def case_summary(case_id, run, request):
    meta = read_json(CASES_DIR / case_id / "meta.json")
    row = run_row(run, case_id)
    review = review_state(case_id)
    policy_id = request.policy_id if request else (meta or {}).get("policy_id", "")
    try:
        received = parse_email(case_id)["date"]
    except OSError:
        received = ""
    return {
        "case_id": case_id,
        "title": title_of(request, meta),
        "policy_id": policy_id,
        "customer": customers().get(policy_id),
        "min_confidence": min(request.confidence.values(), default=None) if request else None,
        "low_confidence": bool(low_fields(request)),
        "status": status_of(row, request, review),
        "received": received,
    }


@app.get("/api/health")
def health():
    return {"ok": True, "worker_model": os.environ.get("WORKER_MODEL", "")}


@app.get("/api/runs")
def runs():
    return list_runs()


def is_real_case(case_id):
    return re.fullmatch(r"C-\d{4}", case_id) is not None


def live_cases():
    ids = sorted(p.name for p in CASES_DIR.iterdir() if p.is_dir() and is_real_case(p.name)) if CASES_DIR.is_dir() else []
    return [case_summary(i, None, load_request(i, None)) for i in ids]


@app.get("/api/cases")
def cases(mode: Literal["live", "eval"] = "live", run: str | None = None):
    if mode == "eval":
        data = load_run(run)
        if not data:
            return []
        ids = list(dict.fromkeys(r["case_id"] for r in data["runs"]))
        return [case_summary(i, data, load_request(i, data)) for i in ids if (CASES_DIR / i).is_dir()]
    return live_cases()


def snapshot_run(mode, run):
    return load_run(run) if mode == "eval" else None


@app.get("/api/cases/{case_id}")
def case(case_id: str, mode: Literal["live", "eval"] = "live", run: str | None = None):
    case_dir(case_id)
    data = snapshot_run(mode, run)
    row = run_row(data, case_id)
    request = load_request(case_id, data)
    events = read_trace(row)
    summary = case_summary(case_id, data, request)
    confidence = request.confidence if request else {}
    email = parse_email(case_id)
    return {
        **summary,
        "email": email,
        "attachments": list_attachments(case_id),
        "request": request.model_dump() if request else None,
        "confidence_bar": bar(),
        "confidence": confidence,
        "low_fields": low_fields(request),
        "run": {
            "id": data["config"]["run_id"],
            "outcome": row["status"],
            "reason": row.get("reason", ""),
            "accurate": row["accurate"],
            "completed": row["completed"],
            "duplicates": row["duplicates"],
            "cost_usd": row["cost_usd"],
            "steps": row["steps"],
            "seconds": row.get("seconds", 0),
        } if row else None,
        "recoveries": sum(e["kind"] == "recover" for e in events),
        "policy_before": row.get("policy_before") if row else None,
        "policy_after": row.get("policy_after") if row else None,
        "ledger": build_ledger(events) if events else {"rows": [], "paused": False},
        "review": review_state(case_id),
        "timeline": build_timeline(request, events, email["date"]),
    }


def read_trace(row):
    if not row or not row.get("trace"):
        return []
    path = (ROOT / row["trace"]).resolve()
    if not path.is_relative_to(ROOT) or not path.is_file():
        return []
    events = []
    for line in path.read_text().splitlines():
        try:
            events.append(TraceEvent.model_validate_json(line).model_dump())
        except ValueError:
            continue
    return events


@app.get("/api/cases/{case_id}/trace")
def trace(case_id: str, run: str | None = None):
    case_dir(case_id)
    return read_trace(run_row(load_run(run), case_id))


@app.get("/api/cases/{case_id}/attachments/{name}")
def attachment(case_id: str, name: str):
    folder = (case_dir(case_id) / "attachments").resolve()
    path = (folder / name).resolve()
    if path.parent != folder or not path.is_file():
        raise HTTPException(404, "no such attachment")
    return FileResponse(path)


class Review(BaseModel):
    action: Literal["approve", "fix", "reject"]
    fields: dict[str, str] = {}
    note: str = ""


def valid_path(request, path):
    parts = path.split(".")
    if len(parts) == 1:
        return parts[0] in TOP_FIELDS
    if len(parts) == 3 and parts[0] == "changes" and parts[1].isdigit() and int(parts[1]) < len(request.changes):
        return parts[2] in type(request.changes[int(parts[1])]).model_fields and parts[2] != "type"
    return False


@app.post("/api/cases/{case_id}/review")
def review(case_id: str, body: Review):
    case_dir(case_id)
    request = load_request(case_id, load_run(None))
    bad = [p for p in body.fields if not request or not valid_path(request, p)]
    if bad:
        raise HTTPException(422, f"unknown field path: {', '.join(bad)}")
    action = "fix" if body.action == "approve" and body.fields else body.action
    state = "rejected" if action == "reject" else "resumed"
    with closing(connect()) as db, db:
        db.execute(
            "INSERT INTO reviews (case_id, action, state, fields, note, ts) VALUES (?, ?, ?, ?, ?, ?)",
            (case_id, action, state, json.dumps(body.fields), body.note, datetime.now(timezone.utc).isoformat()),
        )
    return review_state(case_id)


from api import routes_evals, routes_overview, routes_regression, routes_review  # noqa: E402

for module in (routes_overview, routes_review, routes_evals, routes_regression):
    app.include_router(module.router)
