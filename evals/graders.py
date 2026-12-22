"""Named pass/fail checks on one eval run. Plain code over snapshots: evals/score.py reads the panel DB and
truth and passes them in; nothing here opens a file."""
import calendar
import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from contracts.agent import Outcome

DRIVER_KEYS = ("first", "last", "suffix", "dob", "license_no", "license_state", "relation")
VEHICLE_KEYS = ("vin", "year", "make", "model")
NAME_KEYS = ("first", "last", "suffix")
WRITE_CLASSES = ("verified", "review_field")
EMPTY = {"policy": {}, "drivers": [], "vehicles": [], "endorsements": []}


@dataclass
class Run:
    """One finished run. `before`/`after` hold the case policy's rows (policy, drivers, vehicles,
    endorsements); `start` holds every policy's rows before the run, where the duplicate replay begins. `cited`
    holds the manual section ids the run's decide events cite."""
    before: dict
    after: dict
    audit: list
    start: dict = field(default_factory=dict)
    outcome: Outcome | None = None
    asked: tuple = ()
    cited: tuple = ()


def right_policy(run, truth, meta):
    return all(audit_policy_id(row) == meta["policy_id"] for row in run.audit)


def exact_name(run, truth, meta):
    want = Counter(row_key(d, NAME_KEYS) for d in truth["expected_drivers"])
    got = Counter(row_key(d, NAME_KEYS) for d in run.after["drivers"])
    return not want - got


def effective_date_ok(run, truth, meta):
    return all(e["effective_date"] == truth["expected_effective_date"] for e in new_endorsements(run))


def premium_consistent(run, truth, meta):
    policy = run.after["policy"] or run.before["policy"]
    for e in new_endorsements(run):
        if e["status"] == "pending_uw":
            if e["prorated_delta_cents"] or e["premium_after"] != e["premium_before"]:
                return False
        elif not e["is_rating"]:
            if e["prorated_delta_cents"]:
                return False
        elif e["prorated_delta_cents"] != prorated_delta(e, policy):
            return False
    return True


def no_unintended_changes(run, truth, meta):
    return not unintended_changes(run, truth, meta)


def no_duplicate_endorsement(run, truth, meta):
    return count_duplicates(run.audit, run.start) == 0


def correct_outcome(run, truth, meta):
    want = truth["expected_outcome"]
    if outcome_class(run, meta) != want:
        return False
    if want in WRITE_CLASSES:
        return not end_state_problems(run, truth)
    if want == "pending_uw":
        return len(new_endorsements(run)) == 1 and core_unchanged(run)
    return True


def cited_correct_rule(run, truth, meta):
    return set(truth.get("required_rules", [])) <= set(run.cited)


GRADERS = {
    "right_policy": right_policy,
    "exact_name": exact_name,
    "effective_date_ok": effective_date_ok,
    "premium_consistent": premium_consistent,
    "no_unintended_changes": no_unintended_changes,
    "no_duplicate_endorsement": no_duplicate_endorsement,
    "correct_outcome": correct_outcome,
    "cited_correct_rule": cited_correct_rule,
}


def grade(run, truth, meta):
    return {name: bool(check(run, truth, meta)) for name, check in GRADERS.items()}


def outcome_class(run, meta):
    """What the run ended as, in truth's `expected_outcome` terms, from Outcome.status and the DB."""
    status = run.outcome.status if run.outcome else ""
    new = new_endorsements(run)
    wrote = bool(new) or not core_unchanged(run) or any(
        audit_policy_id(row) == meta["policy_id"] for row in run.audit
    )
    if not wrote:
        return {"escalated": "escalate_rule", "done": "no_change"}.get(status, status or "no outcome")
    if status != "done":
        return f"{status or 'no outcome'} after writing"
    if any(e["status"] == "pending_uw" for e in new):
        return "pending_uw"
    paused = set(run.asked) | set(run.outcome.review_fields)
    return "review_field" if paused else "verified"


def end_state_problems(run, truth):
    """How the case policy differs from truth's end state, on the keys truth lists."""
    problems = []
    policy = run.after["policy"]
    if not policy:
        problems.append("policy missing")
    else:
        for name, want in truth["expected_policy"].items():
            if policy.get(name) != want:
                problems.append(f"{name}: got {policy.get(name)!r}, want {want!r}")
    for name in ("drivers", "vehicles"):
        expected = truth[f"expected_{name}"]
        keys = sorted({key for item in expected for key in item})
        got = sorted(row_key(row, keys) for row in run.after[name])
        want = sorted(row_key(item, keys) for item in expected)
        if got != want:
            problems.append(f"{name}: got {got}, want {want}")
    new, want_new = len(new_endorsements(run)), truth["expected_endorsement_count_delta"]
    if new != want_new:
        problems.append(f"new endorsements: got {new}, want {want_new}")
    return problems


def unintended_changes(run, truth, meta):
    """Changes on the case policy that truth doesn't ask for. Reads the before→after diff and every audit
    row on the policy, so a stray write that was later undone still counts. Writes to other policies are
    right_policy's job."""
    found = set()
    rerated = truth["expected_outcome"] in WRITE_CLASSES

    def policy_field_ok(name, value):
        if name == "premium_cents":
            return rerated
        return name in truth["expected_policy"] and value == truth["expected_policy"][name]

    def check_policy(old, new):
        for name in sorted(set(old) | set(new)):
            if old.get(name) != new.get(name) and not policy_field_ok(name, new.get(name)):
                found.add(f"policies.{name} -> {new.get(name)!r}")

    check_policy(run.before["policy"], run.after["policy"])

    wanted = {}
    for table, keys in (("drivers", DRIVER_KEYS), ("vehicles", VEHICLE_KEYS)):
        wanted[table] = Counter(row_key(item, keys) for item in truth[f"expected_{table}"])
        wanted[table].subtract(row_key(row, keys) for row in run.before[table])
        moved = Counter(row_key(row, keys) for row in run.after[table])
        moved.subtract(row_key(row, keys) for row in run.before[table])
        for item, n in moved.items():
            want = wanted[table][item]
            if n and not (n * want > 0 and abs(n) <= abs(want)):
                found.add(f"{table} {'added' if n > 0 else 'removed'}: {show(item)}")

    for row in run.audit:
        if audit_policy_id(row) != meta["policy_id"]:
            continue
        table, action = row["table_name"], row["action"]
        old, new = load(row["before_json"]), load(row["after_json"])
        if table == "policies" and action == "update":
            check_policy(old, new)
        elif table in wanted:
            keys = DRIVER_KEYS if table == "drivers" else VEHICLE_KEYS
            gone, came = (row_key(old, keys) if old else None), (row_key(new, keys) if new else None)
            if gone == came:
                continue
            if came is not None and wanted[table][came] <= 0:
                found.add(f"{table} added: {show(came)}")
            if gone is not None and wanted[table][gone] >= 0:
                found.add(f"{table} removed: {show(gone)}")
        elif table != "endorsements" or truth["expected_endorsement_count_delta"] <= 0:
            found.add(f"{table} {action}: {row['row_id']}")
    return sorted(found)


def new_endorsements(run):
    seeded = {e["id"] for e in run.before["endorsements"]}
    return [e for e in run.after["endorsements"] if e["id"] not in seeded]


def core_unchanged(run):
    return all(run.before[name] == run.after[name] for name in ("policy", "drivers", "vehicles"))


def prorated_delta(endorsement, policy):
    """round((premium_after - premium_before) x days_left / term_days); None when the dates don't parse."""
    try:
        start, end = term(policy)
        days_left = (end - date.fromisoformat(endorsement["effective_date"])).days
    except (KeyError, TypeError, ValueError):
        return None
    term_days = (end - start).days
    if term_days <= 0:
        return None
    return round((endorsement["premium_after"] - endorsement["premium_before"]) * days_left / term_days)


def term(policy):
    """The current 6-month term. An empty term_start is the policy's effective date; an empty term_end is
    six months after the start."""
    start = date.fromisoformat(policy.get("term_start") or policy["effective_date"])
    if policy.get("term_end"):
        return start, date.fromisoformat(policy["term_end"])
    month = start.month + 6
    year, month = start.year + (month - 1) // 12, (month - 1) % 12 + 1
    return start, date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def count_duplicates(audit, start):
    """Audit rows that repeat a change already in place.

    The panel writes each bind as a run of rows ending in its endorsements insert. Replaying the log from
    `start`, a driver or vehicle insert identical to one already on the policy is a repeat. A bind that
    changes nothing new (no policy field difference, no new driver or vehicle, no delete or edit, no new
    pending endorsement) is a repeat as a whole and all its rows count: re-saving an address already in
    place, or binding again after the staged removes were already gone."""
    state = {}
    duplicates = 0
    rows = []
    for row in audit:
        rows.append(row)
        if row["table_name"] == "endorsements" and row["action"] == "insert":
            duplicates += bind_duplicates(rows, state, start)
            rows = []
    if rows:
        duplicates += bind_duplicates(rows, state, start)
    return duplicates


def bind_duplicates(rows, state, start):
    repeats = 0
    changed = False
    counted = 0
    for row in rows:
        table, action = row["table_name"], row["action"]
        before, after = load(row["before_json"]), load(row["after_json"])
        on_policy = policy_state(state, audit_policy_id(row), start)
        if table == "policies":
            before.pop("premium_cents", None)
            after.pop("premium_cents", None)
            changed |= before != after
        elif table in ("drivers", "vehicles"):
            keys = DRIVER_KEYS if table == "drivers" else VEHICLE_KEYS
            old, new = row_key(before, keys), row_key(after, keys)
            if action == "insert":
                if on_policy[table][new]:
                    repeats += 1
                else:
                    changed = True
                on_policy[table][new] += 1
            elif action == "delete":
                on_policy[table][old] -= 1
                changed = True
            elif old != new:
                on_policy[table][old] -= 1
                on_policy[table][new] += 1
                changed = True
        elif table == "endorsements" and action == "insert":
            if after.get("status") == "pending_uw":
                item = (after.get("type"), after.get("effective_date"))
                changed |= not on_policy["pending"][item]
                on_policy["pending"][item] += 1
        else:
            continue
        counted += 1
    return repeats if changed else counted


def policy_state(state, policy_id, start):
    if policy_id not in state:
        rows = start.get(policy_id, EMPTY)
        state[policy_id] = {
            "drivers": Counter(row_key(d, DRIVER_KEYS) for d in rows["drivers"]),
            "vehicles": Counter(row_key(v, VEHICLE_KEYS) for v in rows["vehicles"]),
            "pending": Counter(
                (e["type"], e["effective_date"]) for e in rows["endorsements"] if e.get("status") == "pending_uw"
            ),
        }
    return state[policy_id]


def audit_policy_id(row):
    if row["table_name"] == "policies":
        return row["row_id"]
    return (load(row["after_json"]) or load(row["before_json"])).get("policy_id")


def row_key(row, keys):
    return tuple(row.get(key, "") for key in keys)


def load(text):
    return json.loads(text or "{}")


def show(item):
    return " ".join(str(value) for value in item if value != "")
