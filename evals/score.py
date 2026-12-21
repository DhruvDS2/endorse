import json
import sqlite3
import tempfile
from contextlib import closing
from functools import cache
from pathlib import Path

from contracts.trace import TraceEvent
from evals import graders
from evals.graders import audit_policy_id
from panel import db

ROOT = Path(__file__).resolve().parent.parent
TRUTH_DIR = ROOT / "data" / "truth"
CASES_DIR = ROOT / "data" / "cases"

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
            "drivers": "SELECT first, last, suffix, dob, license_no, license_state, relation FROM drivers",
            "vehicles": "SELECT vin, year, make, model, value_cents FROM vehicles",
            "endorsements": "SELECT id, type, effective_date, premium_before, premium_after, status, "
                            "prorated_delta_cents, is_rating FROM endorsements",
        }
        snapshot = {"policy": dict(policy)}
        for name, sql in rows.items():
            snapshot[name] = [dict(r) for r in conn.execute(f"{sql} WHERE policy_id = ? ORDER BY id", (policy_id,))]
    return snapshot


def read_state(conn, policy_id):
    policy = conn.execute("SELECT * FROM policies WHERE id = ?", (policy_id,)).fetchone()
    state = {"policy": dict(policy) if policy else {}}
    for table in ("drivers", "vehicles", "endorsements"):
        rows = conn.execute(f"SELECT * FROM {table} WHERE policy_id = ? ORDER BY id", (policy_id,))
        state[table] = [dict(r) for r in rows]
    return state


@cache
def seed_state():
    """Every policy's rows in a freshly reset DB: what each run starts from."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "seed.db"
        db.reset(path)
        with closing(sqlite3.connect(path)) as conn:
            conn.row_factory = sqlite3.Row
            ids = [row[0] for row in conn.execute("SELECT id FROM policies")]
            return {policy_id: read_state(conn, policy_id) for policy_id in ids}


def read_run(db_path, policy_id, outcome=None, asked=(), cited=()):
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        after = read_state(conn, policy_id)
        audit = [dict(row) for row in conn.execute("SELECT * FROM audit_log ORDER BY id")]
    start = seed_state()
    return graders.Run(before=start.get(policy_id, graders.EMPTY), after=after, audit=audit, start=start,
                       outcome=outcome, asked=tuple(asked), cited=tuple(cited))


def truth_path(path, request, truth):
    """Truth's path for the agent's "changes.N.field". Intake may list changes in another order than truth,
    so a change is matched by type, the n-th of a type in the request to the n-th of that type in truth."""
    parts = path.split(".")
    if request is None or len(parts) != 3 or parts[0] != "changes" or not parts[1].isdigit():
        return path
    kinds = [c.type for c in request.changes]
    i = int(parts[1])
    if i >= len(kinds):
        return path
    n = kinds[:i].count(kinds[i])
    same = [j for j, c in enumerate(truth["expected_changes"]) if c["type"] == kinds[i]]
    return f"changes.{same[n]}.{parts[2]}" if n < len(same) else path


def score_case(case_id, db_path, outcome=None, asked=(), trace_path=None, request=None):
    truth, meta = load_truth(case_id), load_meta(case_id)
    policy_id = meta["policy_id"]
    run = read_run(db_path, policy_id, outcome, asked, cited_rules(trace_path))

    details = graders.end_state_problems(run, truth)
    for e in graders.new_endorsements(run):
        if e["effective_date"] != truth["expected_effective_date"]:
            details.append(
                f"{e['id']} effective_date: got {e['effective_date']!r}, want {truth['expected_effective_date']!r}"
            )
    own_writes = sum(audit_policy_id(row) == policy_id for row in run.audit)
    wrong_policy_writes = len(run.audit) - own_writes
    if truth["other_policies_untouched"] and wrong_policy_writes:
        details.append(f"{wrong_policy_writes} audit rows on other policies")
    if truth["should_escalate"] and own_writes:
        details.append(f"should escalate, but {own_writes} audit rows touch the policy")
    accurate = not details

    duplicates = graders.count_duplicates(run.audit, run.start)
    if duplicates:
        details.append(f"{duplicates} duplicate audit rows")

    review = truth["expected_review_fields"]
    paused = {truth_path(p, request, truth) for p in [*asked, *(outcome.review_fields if outcome else [])]}
    missed = [path for path in review if path not in paused]
    if missed:
        details.append(f"never paused on {', '.join(missed)}")
    extra = sorted({p for p in asked if truth_path(p, request, truth) not in review})
    if extra:
        details.append(f"asked about {', '.join(extra)} (not a review field)")

    unintended = graders.unintended_changes(run, truth, meta)
    details += [f"unintended: {change}" for change in unintended]
    grades = graders.grade(run, truth, meta)
    failed = [name for name, ok in grades.items() if not ok]
    if failed:
        details.append(f"failed graders: {', '.join(failed)}")
    ended = graders.outcome_class(run, meta)
    landed = ended in graders.WRITE_CLASSES and not graders.end_state_problems(run, truth)

    status = outcome.status if outcome else ""
    return {
        "case_id": case_id,
        "accurate": accurate,
        "passed": not failed,
        "graders": grades,
        "expected_outcome": truth["expected_outcome"],
        "outcome_class": ended,
        "unintended_changes": len(unintended),
        "verified_changes": len(truth["expected_changes"]) if landed else 0,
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


def trace_events(trace_path):
    if not trace_path or not Path(trace_path).exists():
        return []
    events = []
    for line in Path(trace_path).read_text().splitlines():
        try:
            events.append(TraceEvent.model_validate_json(line))
        except ValueError:
            continue
    return events


def cited_rules(trace_path):
    """Manual section ids cited by the trace's decide events."""
    return tuple(sorted({rule for e in trace_events(trace_path) if e.kind == "decide" for rule in e.rules}))


def trace_totals(trace_path):
    totals = {"cost_usd": 0.0, "tokens": 0, "steps": 0}
    for event in trace_events(trace_path):
        totals["cost_usd"] += event.cost_usd
        totals["tokens"] += event.tokens
        totals["steps"] = max(totals["steps"], event.step)
    return totals


def human_answer(case_id, paths, request=None):
    """What the reviewer types for each C4 path ("changes.1.dob"), from truth. A missing document
    ("documents.bill_of_sale") is answered True, meaning the reviewer got it. Unknown paths get "".
    With the request, a change path is read from the same change in truth, whatever order intake listed it in."""
    truth = load_truth(case_id)
    changes = truth["expected_changes"]
    top = {"policy_id": load_meta(case_id)["policy_id"], "effective_date": truth["expected_effective_date"]}
    answers = {}
    for path in paths:
        parts = truth_path(path, request, truth).split(".")
        if parts[0] == "documents":
            answers[path] = True
        elif len(parts) == 3 and parts[0] == "changes" and parts[1].isdigit() and int(parts[1]) < len(changes):
            answers[path] = changes[int(parts[1])].get(parts[2], "")
        else:
            answers[path] = top.get(path, "")
    return answers


def aggregate(rows):
    n = len(rows)
    escalated = [r for r in rows if r["escalated"]]
    should = [r for r in rows if r["should_escalate"]]
    review = [r for r in rows if r["review_expected"]]
    groups = pass_k(rows)
    counts = {
        "runs": n,
        "accurate": sum(r["accurate"] for r in rows),
        "passed": sum(passed(r) for r in rows),
        "pass_k_passed": groups[0],
        "pass_k_groups": groups[1],
        "completed": sum(r["completed"] for r in rows),
        "duplicates": sum(r["duplicates"] for r in rows),
        "unintended_changes": sum(r.get("unintended_changes", 0) for r in rows),
        "wrong_policy_writes": sum(r["wrong_policy_writes"] for r in rows),
        "correct_outcome": sum(r.get("graders", {}).get("correct_outcome", False) for r in rows),
        "escalated": len(escalated),
        "escalated_correctly": sum(r["should_escalate"] for r in escalated),
        "should_escalate": len(should),
        "should_escalate_caught": sum(r["escalated"] for r in should),
        "review_expected": len(review),
        "review_found": sum(r["review_found"] for r in review),
        "verified_changes": sum(r.get("verified_changes", 0) for r in rows),
        "cost_usd": sum(r["cost_usd"] for r in rows),
        "seconds": sum(r.get("seconds", 0.0) for r in rows),
    }
    by_outcome = {}
    for r in rows:
        if "expected_outcome" in r:
            cls = by_outcome.setdefault(r["expected_outcome"], {"runs": 0, "correct": 0})
            cls["runs"] += 1
            cls["correct"] += r["graders"]["correct_outcome"]
    names = list(graders.GRADERS)
    grader_passes = {name: sum(r.get("graders", {}).get(name, False) for r in rows) for name in names}
    return {
        **counts,
        "accuracy": ratio(counts["accurate"], n),
        "pass_at_1": ratio(counts["passed"], n),
        "pass_k": ratio(counts["pass_k_passed"], counts["pass_k_groups"]),
        "completion": ratio(counts["completed"], n),
        "correct_escalation": ratio(counts["correct_outcome"], n),
        "by_outcome": by_outcome,
        "grader_passes": grader_passes,
        "grader_rates": {name: ratio(grader_passes[name], n) for name in names},
        "escalation_precision": ratio(counts["escalated_correctly"], counts["escalated"]),
        "escalation_recall": ratio(counts["should_escalate_caught"], counts["should_escalate"]),
        "review_recall": ratio(counts["review_found"], counts["review_expected"]),
        "cost_per_case": ratio(counts["cost_usd"], n),
        "cost_per_verified_change": ratio(counts["cost_usd"], counts["verified_changes"]),
        "seconds_per_case": ratio(counts["seconds"], n),
        "mean_steps": ratio(sum(r["steps"] for r in rows), n),
        "mean_seconds": ratio(counts["seconds"], n),
    }


def passed(row):
    return row.get("passed", row["accurate"])


def pass_k(rows):
    """(groups where every run passed, groups): a group is one case x fault x model, holding its k runs."""
    groups = {}
    for r in rows:
        key = (r["case_id"], r.get("fault", "none"), r.get("model", ""))
        groups[key] = groups.get(key, True) and passed(r)
    return sum(groups.values()), len(groups)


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
