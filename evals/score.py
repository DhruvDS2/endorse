import json
import sqlite3
from collections import Counter
from contextlib import closing
from functools import cache
from pathlib import Path

from contracts.trace import TraceEvent

ROOT = Path(__file__).resolve().parent.parent
TRUTH_DIR = ROOT / "data" / "truth"
CASES_DIR = ROOT / "data" / "cases"
SEED = ROOT / "data" / "seed" / "policies.json"

DRIVER_KEYS = ("first", "last", "dob", "license_no", "license_state", "relation")
VEHICLE_KEYS = ("vin", "year", "make", "model")
UNSCORED_FIELDS = ("type", "reason")


def load_truth(case_id):
    return json.loads((TRUTH_DIR / f"{case_id}.json").read_text())


def load_meta(case_id):
    return json.loads((CASES_DIR / case_id / "meta.json").read_text())


def policy_snapshot(case_id, db_path):
    policy_id = load_meta(case_id)["policy_id"]
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        policy = conn.execute("SELECT * FROM policies WHERE id = ?", (policy_id,)).fetchone()
        if policy is None:
            return None
        rows = {
            "drivers": "SELECT first, last, dob, license_no, license_state, relation FROM drivers",
            "vehicles": "SELECT vin, year, make, model, value_cents FROM vehicles",
            "endorsements": "SELECT id, type, effective_date, premium_before, premium_after FROM endorsements",
        }
        snapshot = {"policy": dict(policy)}
        for name, sql in rows.items():
            snapshot[name] = [dict(r) for r in conn.execute(f"{sql} WHERE policy_id = ? ORDER BY id", (policy_id,))]
    return snapshot


def score_case(case_id, db_path, outcome=None, asked=(), trace_path=None):
    truth = load_truth(case_id)
    policy_id = load_meta(case_id)["policy_id"]
    details = []

    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        policy = conn.execute("SELECT * FROM policies WHERE id = ?", (policy_id,)).fetchone()
        drivers = conn.execute("SELECT * FROM drivers WHERE policy_id = ?", (policy_id,)).fetchall()
        vehicles = conn.execute("SELECT * FROM vehicles WHERE policy_id = ?", (policy_id,)).fetchall()
        endorsements = conn.execute("SELECT * FROM endorsements WHERE policy_id = ?", (policy_id,)).fetchall()
        audit = conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall()

    if policy is None:
        details.append(f"policy {policy_id} missing")
    else:
        for field, expected in truth["expected_policy"].items():
            if policy[field] != expected:
                details.append(f"{field}: got {policy[field]!r}, want {expected!r}")

    for name, rows, expected in (
        ("drivers", drivers, truth["expected_drivers"]),
        ("vehicles", vehicles, truth["expected_vehicles"]),
    ):
        keys = sorted({key for item in expected for key in item})
        got = sorted(tuple(row[k] for k in keys) for row in rows)
        want = sorted(tuple(item[k] for k in keys) for item in expected)
        if got != want:
            details.append(f"{name}: got {got}, want {want}")

    seeded = {e["id"] for e in seed_policies().get(policy_id, {}).get("endorsements", [])}
    new = [e for e in endorsements if e["id"] not in seeded]
    want_new = truth["expected_endorsement_count_delta"]
    if len(new) != want_new:
        details.append(f"new endorsements: got {len(new)}, want {want_new}")
    for e in new:
        if e["effective_date"] != truth["expected_effective_date"]:
            details.append(
                f"{e['id']} effective_date: got {e['effective_date']!r}, want {truth['expected_effective_date']!r}"
            )

    own_writes = sum(audit_policy_id(row) == policy_id for row in audit)
    wrong_policy_writes = len(audit) - own_writes
    if truth["other_policies_untouched"] and wrong_policy_writes:
        details.append(f"{wrong_policy_writes} audit rows on other policies")
    if truth["should_escalate"] and own_writes:
        details.append(f"should escalate, but {own_writes} audit rows touch the policy")
    accurate = not details

    duplicates = count_duplicates(audit)
    if duplicates:
        details.append(f"{duplicates} duplicate audit rows")

    review = truth["expected_review_fields"]
    paused = set(asked) | set(outcome.review_fields if outcome else [])
    missed = [path for path in review if path not in paused]
    if missed:
        details.append(f"never paused on {', '.join(missed)}")
    extra = sorted(set(asked) - set(review))
    if extra:
        details.append(f"asked about {', '.join(extra)} (not a review field)")

    status = outcome.status if outcome else ""
    return {
        "case_id": case_id,
        "accurate": accurate,
        "passed": accurate,
        "completed": status in ("done", "escalated"),
        "escalated": status == "escalated",
        "should_escalate": truth["should_escalate"],
        "review_expected": bool(review),
        "review_found": bool(review) and not missed,
        "duplicates": duplicates,
        "wrong_policy_writes": wrong_policy_writes,
        **trace_totals(trace_path),
        "details": details,
    }


def count_duplicates(audit):
    """Audit rows that repeat a change already in place.

    The panel writes each Save as a run of rows ending in its endorsements insert. Replaying the log
    from the seed, a driver or vehicle insert identical to one already on the policy is a repeat.
    A Save that changes nothing new (no address difference, no new driver or vehicle, no delete) is a
    repeat as a whole and all its rows count: re-saving an address already in place, or saving an
    endorsement whose staged removes were already gone."""
    state = {}
    duplicates = 0
    save = []
    for row in audit:
        save.append(row)
        if row["table_name"] == "endorsements" and row["action"] == "insert":
            duplicates += save_duplicates(save, state)
            save = []
    if save:
        duplicates += save_duplicates(save, state)
    return duplicates


def save_duplicates(rows, state):
    repeats = 0
    changed = False
    for row in rows:
        table = row["table_name"]
        before = json.loads(row["before_json"] or "{}")
        after = json.loads(row["after_json"] or "{}")
        if table == "policies":
            before.pop("premium_cents", None)
            after.pop("premium_cents", None)
            changed |= before != after
        elif table in ("drivers", "vehicles"):
            on_policy = policy_state(state, audit_policy_id(row))[table]
            keys = DRIVER_KEYS if table == "drivers" else VEHICLE_KEYS
            item = tuple((after or before).get(k) for k in keys)
            if row["action"] == "insert":
                if on_policy[item]:
                    repeats += 1
                else:
                    changed = True
                on_policy[item] += 1
            elif row["action"] == "delete":
                on_policy[item] -= 1
                changed = True
    return repeats if changed else len(rows)


def policy_state(state, policy_id):
    if policy_id not in state:
        seed = seed_policies().get(policy_id, {})
        state[policy_id] = {
            "drivers": Counter(tuple(d.get(k) for k in DRIVER_KEYS) for d in seed.get("drivers", [])),
            "vehicles": Counter(tuple(v.get(k) for k in VEHICLE_KEYS) for v in seed.get("vehicles", [])),
        }
    return state[policy_id]


def audit_policy_id(row):
    if row["table_name"] == "policies":
        return row["row_id"]
    data = json.loads(row["after_json"] or row["before_json"] or "{}")
    return data.get("policy_id")


@cache
def seed_policies():
    return {policy["id"]: policy for policy in json.loads(SEED.read_text())}


def trace_totals(trace_path):
    totals = {"cost_usd": 0.0, "tokens": 0, "steps": 0}
    if not trace_path or not Path(trace_path).exists():
        return totals
    for line in Path(trace_path).read_text().splitlines():
        try:
            event = TraceEvent.model_validate_json(line)
        except ValueError:
            continue
        totals["cost_usd"] += event.cost_usd
        totals["tokens"] += event.tokens
        totals["steps"] = max(totals["steps"], event.step)
    return totals


def human_answer(case_id, paths):
    """What the reviewer types for each C4 path ("changes.1.dob"), from truth. Unknown paths get ""."""
    truth = load_truth(case_id)
    changes = truth["expected_changes"]
    top = {"policy_id": load_meta(case_id)["policy_id"], "effective_date": truth["expected_effective_date"]}
    answers = {}
    for path in paths:
        parts = path.split(".")
        if len(parts) == 3 and parts[0] == "changes" and parts[1].isdigit() and int(parts[1]) < len(changes):
            answers[path] = changes[int(parts[1])].get(parts[2], "")
        else:
            answers[path] = top.get(path, "")
    return answers


def aggregate(rows):
    n = len(rows)
    escalated = [r for r in rows if r["escalated"]]
    should = [r for r in rows if r["should_escalate"]]
    review = [r for r in rows if r["review_expected"]]
    counts = {
        "runs": n,
        "accurate": sum(r["accurate"] for r in rows),
        "completed": sum(r["completed"] for r in rows),
        "duplicates": sum(r["duplicates"] for r in rows),
        "wrong_policy_writes": sum(r["wrong_policy_writes"] for r in rows),
        "escalated": len(escalated),
        "escalated_correctly": sum(r["should_escalate"] for r in escalated),
        "should_escalate": len(should),
        "should_escalate_caught": sum(r["escalated"] for r in should),
        "review_expected": len(review),
        "review_found": sum(r["review_found"] for r in review),
        "cost_usd": sum(r["cost_usd"] for r in rows),
    }
    return {
        **counts,
        "accuracy": ratio(counts["accurate"], n),
        "completion": ratio(counts["completed"], n),
        "escalation_precision": ratio(counts["escalated_correctly"], counts["escalated"]),
        "escalation_recall": ratio(counts["should_escalate_caught"], counts["should_escalate"]),
        "review_recall": ratio(counts["review_found"], counts["review_expected"]),
        "cost_per_case": ratio(counts["cost_usd"], n),
        "mean_steps": ratio(sum(r["steps"] for r in rows), n),
        "mean_seconds": ratio(sum(r.get("seconds", 0.0) for r in rows), n),
    }


def ratio(num, den):
    return num / den if den else None


def score_intake(case_id, request, bar=0.85, cases_dir=CASES_DIR, truth_dir=TRUTH_DIR):
    truth = json.loads((Path(truth_dir) / f"{case_id}.json").read_text())
    meta = json.loads((Path(cases_dir) / case_id / "meta.json").read_text())
    missing = set(request.get("missing", []))
    confidence = request.get("confidence", {})

    def flagged(path):
        return path in missing or confidence.get(path, 0.0) < bar

    def sent_to_review(path):
        return path in missing or confidence.get(path, bar) < bar

    result = {"case_id": case_id, "correct": 0, "flagged": 0, "confident_error": 0, "needless_review": 0,
              "errors": []}

    def check(path, got, want):
        if got == want:
            result["correct"] += 1
            result["needless_review"] += sent_to_review(path)
        elif flagged(path):
            result["flagged"] += 1
        else:
            result["confident_error"] += 1
            result["errors"].append(f"{path}: got {got!r}, want {want!r}")

    check("policy_id", request.get("policy_id", ""), meta["policy_id"])
    check("effective_date", request.get("effective_date", ""), truth["expected_effective_date"])

    seen = {}
    for j, want in enumerate(truth["expected_changes"]):
        kind = want["type"]
        n = seen[kind] = seen.get(kind, -1) + 1
        matches = [(i, c) for i, c in enumerate(request.get("changes", [])) if c.get("type") == kind]
        i, got = matches[n] if n < len(matches) else (j, {})
        for name, value in want.items():
            if name not in UNSCORED_FIELDS:
                check(f"changes.{i}.{name}", got.get(name, ""), value)

    review = truth["expected_review_fields"]
    result["review_expected"] = len(review)
    result["review_found"] = sum(flagged(path) for path in review)
    result["sent_to_review"] = bool(missing) or any(c < bar for c in confidence.values())
    return result
