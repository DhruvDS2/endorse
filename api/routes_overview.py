import os
from contextlib import closing
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter

from api import app as core

router = APIRouter()

RANGE_DAYS = {"today": 1, "7d": 7, "30d": 30}
REVIEW_TEXT = {"approve": "approved", "fix": "fixed and approved", "reject": "rejected"}


def now():
    return datetime.now().astimezone()


def local(ts):
    try:
        return datetime.fromisoformat(ts).astimezone()
    except (TypeError, ValueError):
        return None


def run_rows():
    """Every row of every results file with the time it finished and its trace events."""
    out = []
    for path in core.RESULTS_DIR.glob("*.json") if core.RESULTS_DIR.is_dir() else []:
        data = core.read_json(path)
        if not data or "config" not in data:
            continue
        for row in data.get("runs", []):
            if not core.is_real_case(row["case_id"]):
                continue
            events = core.read_trace(row)
            when = local(events[-1]["ts"]) if events else None
            when = when or datetime.fromtimestamp(path.stat().st_mtime).astimezone()
            out.append({"run": data["config"]["run_id"], "row": row, "events": events, "when": when})
    return out


def reviews_since(start):
    with closing(core.connect()) as db:
        rows = db.execute("SELECT case_id, action, ts FROM reviews ORDER BY id").fetchall()
    return [(c, a, local(t)) for c, a, t in rows if core.is_real_case(c) and local(t) and local(t) >= start]


def wait_text(delta):
    minutes = int(delta.total_seconds() // 60)
    if minutes < 60:
        return f"{max(minutes, 0)} min"
    if minutes < 60 * 48:
        return f"{minutes // 60} h"
    return f"{minutes // (60 * 24)} d"


def buckets(rows, start, end, hourly):
    step = timedelta(hours=1) if hourly else timedelta(days=1)
    slots, t = [], start
    while t <= end:
        slots.append({"label": f"{t.hour}" if hourly else t.strftime("%b %-d"), "done": 0, "recovered": 0, "review": 0})
        t += step
    for item in rows:
        kind = {"done": None, "escalated": "review"}.get(item["row"]["status"], "skip")
        if kind == "skip":
            continue
        kind = kind or ("recovered" if any(e["kind"] == "recover" for e in item["events"]) else "done")
        i = int((item["when"] - start) / step)
        if 0 <= i < len(slots):
            slots[i][kind] += 1
    return slots


@router.get("/api/overview")
def overview(range: Literal["today", "7d", "30d"] = "today"):
    end = now()
    start = end.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=RANGE_DAYS[range] - 1)
    hourly = range == "today"
    all_rows = run_rows()
    rows = [r for r in all_rows if start <= r["when"] <= end]
    reviewed = {c for c, _, _ in reviews_since(start)}

    done = [r for r in rows if r["row"]["status"] == "done"]
    closed = [r for r in rows if r["row"]["status"] == "done" or r["row"]["case_id"] in reviewed]
    handled = [r for r in done if r["row"]["case_id"] not in reviewed]

    newest = max(all_rows, key=lambda r: r["when"])["run"] if all_rows else None
    newest_rows = [r for r in all_rows if r["run"] == newest]

    waiting = [c for c in core.live_cases() if c["status"] == "review"]
    received = [t for t in (local((c["received"] or "").replace(" ", "T")) for c in waiting) if t]

    cost = sum(r["row"].get("cost_usd", 0) for r in rows)
    cap = float(os.environ.get("SPEND_CAP_USD", "5"))

    activity = [
        {"ts": t.isoformat(), "case_id": c, "tone": "review" if a == "reject" else "done",
         "text": f"{c} {REVIEW_TEXT[a]}", "detail": "Human review"}
        for c, a, t in reviews_since(start)
    ]
    for r in rows:
        row, recovered = r["row"], sum(e["kind"] == "recover" for e in r["events"])
        if row["status"] == "done":
            text, tone = (f"{row['case_id']} recovered", "recovered") if recovered else (f"{row['case_id']} done", "done")
            detail = f"{recovered} recoveries, no duplicate" if recovered else f"{row.get('steps', 0)} steps"
        elif row["status"] == "escalated":
            text, tone, detail = f"{row['case_id']} paused for review", "review", row.get("reason") or "Escalated"
        else:
            text, tone, detail = f"{row['case_id']} failed", "failed", row.get("reason") or row["status"]
        activity.append({"ts": r["when"].isoformat(), "case_id": row["case_id"], "tone": tone, "text": text, "detail": detail})
    activity.sort(key=lambda a: a["ts"], reverse=True)

    return {
        "range": range,
        "unit": "hour" if hourly else "day",
        "handled": {"percent": round(100 * len(handled) / len(closed)) if closed else None,
                    "handled": len(handled), "closed": len(closed)},
        "duplicates": {
            "count": sum(r["row"].get("duplicates", 0) for r in newest_rows) if newest else None,
            "run": newest,
            "recoveries": sum(e["kind"] == "recover" for r in newest_rows for e in r["events"]) if newest else None,
        },
        "review": {"count": len(waiting),
                   "oldest": wait_text(end - min(received)) if received else None},
        "cost": {"usd": round(cost, 4) if rows else None,
                 "per_case": round(cost / len(rows), 4) if rows else None, "cap": cap},
        "bars": buckets(rows, start, end, hourly) if rows else None,
        "activity": activity[:8],
    }
