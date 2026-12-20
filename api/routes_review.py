import re
import statistics
from contextlib import closing
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from api import app as core
from api.ledger import build_ledger

router = APIRouter()


def parse_received(text):
    try:
        return datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def parse_ts(text):
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def regression_passing():
    newest = None
    for path in core.RESULTS_DIR.glob("*.json") if core.RESULTS_DIR.is_dir() else []:
        data = core.read_json(path)
        cfg = (data or {}).get("config")
        if not cfg:
            continue
        cases = cfg.get("cases") or []
        if cfg.get("set") == "regression" or (cases and all(c.startswith("reg_") for c in cases)):
            if newest is None or path.stat().st_mtime > newest[0]:
                newest = (path.stat().st_mtime, data)
    if not newest:
        return None
    overall = newest[1].get("aggregates", {}).get("overall", {})
    return {"accurate": overall.get("accurate", 0), "runs": overall.get("runs", 0)}


def median_clear_seconds(received):
    with closing(core.connect()) as db:
        rows = db.execute("SELECT case_id, MIN(ts) FROM reviews GROUP BY case_id").fetchall()
    spans = []
    for case_id, ts in rows:
        start, end = received.get(case_id), parse_ts(ts)
        if start and end and end >= start:
            spans.append((end - start).total_seconds())
    return statistics.median(spans) if spans else None


@router.get("/api/review-queue")
def review_queue():
    run = core.load_run(None)
    now = datetime.now(timezone.utc)
    ids = sorted(p.name for p in core.CASES_DIR.iterdir() if p.is_dir()) if core.CASES_DIR.is_dir() else []
    waiting, received = [], {}
    for case_id in ids:
        if case_id.startswith("reg_"):
            continue
        request = core.load_request(case_id, run)
        summary = core.case_summary(case_id, run, request)
        got = parse_received(summary["received"])
        received[case_id] = got
        if summary["status"] != "review":
            continue
        row = core.run_row(run, case_id)
        low = core.low_fields(request)
        names = [core.FIELD_NAMES.get(p.split(".")[-1], p.split(".")[-1].replace("_", " ")) for p in low]
        blocked = not low and row is not None and row["status"] == "escalated"
        reason = (row or {}).get("reason") or (f"Needs a human look: {', '.join(names)}." if names else "Needs review.")
        events = core.read_trace(row)
        insured = ((row or {}).get("policy_before") or {}).get("policy", {}).get("insured_name")
        sender = core.parse_email(case_id)["from"]
        waiting.append({
            "case_id": case_id,
            "title": summary["title"],
            "type": "rule_block" if blocked else "missing_field",
            "reason": reason,
            "customer": insured or sender,
            "received": summary["received"],
            "waiting_seconds": max(0, int((now - got).total_seconds())) if got else None,
            "partly_done": any(r["action"].startswith("Saved") for r in build_ledger(events)["rows"]),
        })
    waiting.sort(key=lambda w: (parse_received(w["received"]) is None, w["received"]))
    saved = sum(1 for p in core.CASES_DIR.glob("reg_*") if p.is_dir()) if core.CASES_DIR.is_dir() else 0
    return {
        "waiting": waiting,
        "median_clear_seconds": median_clear_seconds(received),
        "partly_done": sum(w["partly_done"] for w in waiting),
        "regression": {"saved": saved, "passing": regression_passing()},
    }


@router.get("/api/traces")
def traces():
    out = []
    files = sorted(
        core.RESULTS_DIR.glob("*.json") if core.RESULTS_DIR.is_dir() else [],
        key=lambda p: p.stat().st_mtime, reverse=True,
    )
    for path in files:
        data = core.read_json(path)
        if not data or "config" not in data:
            continue
        cfg = data["config"]
        seen = {}
        for row in data.get("runs", []):
            key = (row["case_id"], row.get("fault", "none"))
            k = seen[key] = seen.get(key, -1) + 1
            out.append({
                "run_id": cfg["run_id"], "case_id": row["case_id"], "fault": key[1], "k": k,
                "model": cfg.get("model", ""), "status": row.get("status", ""),
                "has_trace": bool(row.get("trace")),
            })
    return out


@router.get("/api/traces/{run_id}/{case_id}")
def trace_events(run_id: str, case_id: str, fault: str = "none", k: int = 0):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", case_id):
        raise HTTPException(404, "no such case")
    data = core.load_run(run_id)
    rows = [r for r in (data or {}).get("runs", []) if r["case_id"] == case_id and r.get("fault", "none") == fault]
    if not data or not 0 <= k < len(rows):
        raise HTTPException(404, "no such run")
    row = rows[k]
    events = core.read_trace(row)
    meta = core.read_json(core.CASES_DIR / case_id / "meta.json")
    title = core.title_of(core.load_request(case_id, data), meta) if (core.CASES_DIR / case_id).is_dir() else case_id
    return {
        "run_id": run_id, "case_id": case_id, "fault": fault, "k": k, "title": title,
        "status": row.get("status", ""), "steps": row.get("steps", len(events)),
        "recoveries": sum(e["kind"] == "recover" for e in events),
        "seconds": row.get("seconds", 0), "cost_usd": row.get("cost_usd", 0),
        "events": events,
    }
