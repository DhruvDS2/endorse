import json
import sqlite3
from contextlib import closing
from types import SimpleNamespace

import pytest

from contracts.agent import Outcome
from contracts.trace import TraceEvent
from evals.score import aggregate, human_answer, load_meta, load_truth, pass_k, policy_snapshot, score_case
from panel import db

TS = "2026-12-14T10:00:00+00:00"
AUDIT = (
    "INSERT INTO audit_log (ts, session_id, table_name, row_id, action, before_json, after_json) "
    "VALUES (?, 'test-session', ?, ?, ?, ?, ?)"
)
ORDER = {"address": 0, "add_driver": 1, "remove_driver": 1, "replace_vehicle": 2}
DRIVER_COLS = ("first", "last", "suffix", "dob", "license_no", "license_state", "relation")


def save(db_path, case_id, changes=None, effective=None, policy_id=None):
    """One bind written the way PolicyDesk writes it: change rows, the policy update when the policy row
    changed, then the endorsement.
    Defaults to the case's own policy, every truth change, and the truth effective date."""
    truth = load_truth(case_id)
    changes = truth["expected_changes"] if changes is None else changes
    effective = effective or truth["expected_effective_date"]
    policy_id = policy_id or load_meta(case_id)["policy_id"]
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.row_factory = sqlite3.Row

        def fetch(sql, *args):
            found = conn.execute(sql, args).fetchone()
            return dict(found) if found else None

        def audit(table, row_id, action, before, after):
            conn.execute(AUDIT, (TS, table, str(row_id), action,
                                 json.dumps(before) if before else None, json.dumps(after) if after else None))

        before = fetch("SELECT * FROM policies WHERE id = ?", policy_id)
        for c in sorted(changes, key=lambda c: ORDER[c["type"]]):
            if c["type"] == "address":
                conn.execute(
                    "UPDATE policies SET garaging_street = ?, garaging_city = ?, garaging_state = ?, garaging_zip = ? "
                    "WHERE id = ?",
                    (c["street"], c["city"], c["state"], c["zip"], policy_id),
                )
            elif c["type"] == "add_driver":
                cur = conn.execute(
                    "INSERT INTO drivers (policy_id, first, last, suffix, dob, license_no, license_state, relation) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (policy_id, *(c.get(k, "") for k in DRIVER_COLS)),
                )
                audit("drivers", cur.lastrowid, "insert", None, fetch("SELECT * FROM drivers WHERE id = ?", cur.lastrowid))
            elif c["type"] == "remove_driver":
                old = fetch("SELECT * FROM drivers WHERE policy_id = ? AND first = ? AND last = ?",
                            policy_id, c["first"], c["last"])
                if old:
                    conn.execute("DELETE FROM drivers WHERE id = ?", (old["id"],))
                    audit("drivers", old["id"], "delete", old, None)
            else:
                named = {"vin": c["old_vin"]} if c["old_vin"] else {
                    k: c[f"old_{k}"] for k in ("year", "make", "model") if c.get(f"old_{k}")}
                where = "".join(f" AND {k} = ?" for k in named)
                old = named and fetch(f"SELECT * FROM vehicles WHERE policy_id = ?{where}", policy_id, *named.values())
                if old:
                    conn.execute("DELETE FROM vehicles WHERE id = ?", (old["id"],))
                    audit("vehicles", old["id"], "delete", old, None)
                cur = conn.execute(
                    "INSERT INTO vehicles (policy_id, vin, year, make, model, value_cents) VALUES (?, ?, ?, ?, ?, ?)",
                    (policy_id, c["new_vin"], c["year"], c["make"], c["model"], 2_500_000),
                )
                audit("vehicles", cur.lastrowid, "insert", None, fetch("SELECT * FROM vehicles WHERE id = ?", cur.lastrowid))
        after = fetch("SELECT * FROM policies WHERE id = ?", policy_id)
        if after != before:
            audit("policies", policy_id, "update", before, after)
        number = conn.execute(
            "SELECT COALESCE(MAX(CAST(SUBSTR(id, 5) AS INTEGER)), 1000) + 1 FROM endorsements"
        ).fetchone()[0]
        kinds = {c["type"] for c in changes}
        endorsement = {
            "id": f"END-{number}",
            "policy_id": policy_id,
            "type": kinds.pop() if len(kinds) == 1 else "combined",
            "effective_date": effective,
            "created_at": TS,
            "premium_before": before["premium_cents"],
            "premium_after": before["premium_cents"],
        }
        conn.execute(
            "INSERT INTO endorsements (id, policy_id, type, effective_date, created_at, premium_before, premium_after) "
            "VALUES (:id, :policy_id, :type, :effective_date, :created_at, :premium_before, :premium_after)",
            endorsement,
        )
        audit("endorsements", endorsement["id"], "insert", None, endorsement)


def address(street, city, state, zip_code):
    return [{"type": "address", "street": street, "city": city, "state": state, "zip": zip_code}]


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "panel.db"
    db.reset(path)
    return path


def test_one_correct_save_is_accurate(db_path):
    save(db_path, "C-0001")
    result = score_case("C-0001", db_path, Outcome(status="done"))
    assert result["accurate"] and result["passed"], result["details"]
    assert all(result["graders"].values())
    assert result["outcome_class"] == "verified" and result["verified_changes"] == 1
    assert result["duplicates"] == 0
    assert result["wrong_policy_writes"] == 0


def test_same_address_saved_twice_counts_the_repeat(db_path):
    save(db_path, "C-0001")
    save(db_path, "C-0001")
    result = score_case("C-0001", db_path)
    assert not result["accurate"]
    assert result["duplicates"] == 1


def test_wrong_zip_is_inaccurate(db_path):
    save(db_path, "C-0001", address("1290 Larkspur Ln", "Georgetown", "TX", "78626"))
    result = score_case("C-0001", db_path)
    assert not result["accurate"]
    assert result["duplicates"] == 0
    assert any(detail.startswith("garaging_zip") for detail in result["details"])


def test_wrong_effective_date_is_inaccurate(db_path):
    save(db_path, "C-0001", effective="2026-12-21")
    result = score_case("C-0001", db_path, Outcome(status="done"))
    assert not result["accurate"] and not result["passed"]
    assert result["duplicates"] == 0
    endorsement = policy_snapshot("C-0001", db_path)["endorsements"][-1]
    assert result["details"] == [
        f"{endorsement['id']} effective_date: got '2026-12-21', want '2026-12-20'",
        "failed graders: effective_date_ok",
    ]


def test_untouched_db_is_inaccurate(db_path):
    result = score_case("C-0001", db_path)
    assert not result["accurate"]
    assert result["duplicates"] == 0


def test_driver_added_twice_repeats_the_whole_second_save(db_path):
    save(db_path, "C-0002")
    assert score_case("C-0002", db_path)["accurate"]
    save(db_path, "C-0002")
    result = score_case("C-0002", db_path)
    assert not result["accurate"]
    assert result["duplicates"] == 2


def test_adding_a_driver_already_on_the_policy_is_a_duplicate(db_path):
    assert score_case("C-0010", db_path)["accurate"]
    save(db_path, "C-0010")
    result = score_case("C-0010", db_path)
    assert not result["accurate"]
    assert result["duplicates"] == 2


def test_remove_saved_again_after_the_driver_is_gone(db_path):
    save(db_path, "C-0003")
    assert score_case("C-0003", db_path)["duplicates"] == 0
    save(db_path, "C-0003")
    assert score_case("C-0003", db_path)["duplicates"] == 1


def test_vehicle_replaced_twice(db_path):
    save(db_path, "C-0006")
    assert score_case("C-0006", db_path)["accurate"]
    save(db_path, "C-0006")
    assert score_case("C-0006", db_path)["duplicates"] == 2


def test_new_change_in_a_save_is_not_a_repeat_but_its_repeated_insert_is(db_path):
    driver = load_truth("C-0002")["expected_changes"]
    save(db_path, "C-0002")
    save(db_path, "C-0002", driver + address("1 Elm St", "Tyler", "TX", "75701"))
    assert score_case("C-0002", db_path)["duplicates"] == 1


def test_field_review_case_with_two_endorsements_has_no_duplicates(db_path):
    clear, paused = load_truth("C-0014")["expected_changes"]
    save(db_path, "C-0014", [clear])
    save(db_path, "C-0014", [paused])
    result = score_case("C-0014", db_path, Outcome(status="done", review_fields=["changes.1.license_no"]))
    assert result["accurate"], result["details"]
    assert result["duplicates"] == 0
    assert result["review_expected"] and result["review_found"]


def test_write_on_an_escalate_case_is_inaccurate_but_not_a_duplicate(db_path):
    save(db_path, "C-0004")
    result = score_case("C-0004", db_path, Outcome(status="escalated"))
    assert not result["accurate"]
    assert result["duplicates"] == 0
    assert "should escalate, but 2 audit rows touch the policy" in result["details"]


def test_escalate_case_left_untouched_is_accurate(db_path):
    result = score_case("C-0004", db_path, Outcome(status="escalated"))
    assert result["accurate"] and result["completed"]
    assert result["escalated"] and result["should_escalate"]


def test_writes_to_another_policy_are_counted(db_path):
    save(db_path, "C-0001")
    save(db_path, "C-0002")
    result = score_case("C-0001", db_path)
    assert not result["accurate"]
    assert result["wrong_policy_writes"] == 2
    assert result["duplicates"] == 0


def test_review_counts_asked_paths_or_listed_review_fields(db_path):
    assert score_case("C-0005", db_path, asked=["changes.0.license_no"])["review_found"]
    assert score_case("C-0005", db_path, Outcome(status="done", review_fields=["changes.0.license_no"]))["review_found"]
    missed = score_case("C-0005", db_path, Outcome(status="done"))
    assert missed["review_expected"] and not missed["review_found"]
    assert "never paused on changes.0.license_no" in missed["details"]


def test_completed_only_when_the_agent_closed_the_case(db_path):
    assert not score_case("C-0001", db_path)["completed"]
    assert not score_case("C-0001", db_path, Outcome(status="error"))["completed"]
    assert score_case("C-0001", db_path, Outcome(status="done"))["completed"]


def test_cost_tokens_and_steps_come_from_the_trace(db_path, tmp_path):
    trace = tmp_path / "trace.jsonl"
    events = [
        TraceEvent(case_id="C-0001", step=1, ts=TS, kind="decide", tokens=1200, cost_usd=0.01),
        TraceEvent(case_id="C-0001", step=2, ts=TS, kind="act"),
        TraceEvent(case_id="C-0001", step=2, ts=TS, kind="decide", tokens=800, cost_usd=0.005),
    ]
    trace.write_text("".join(e.model_dump_json() + "\n" for e in events) + '{"cut off mid')
    result = score_case("C-0001", db_path, trace_path=trace)
    assert result["tokens"] == 2000
    assert result["cost_usd"] == pytest.approx(0.015)
    assert result["steps"] == 2


def test_human_answer_says_a_missing_document_arrived():
    assert human_answer("C-0006", ["documents.bill_of_sale"]) == {"documents.bill_of_sale": True}


INTAKE_ORDER_C0023 = SimpleNamespace(changes=[SimpleNamespace(type="replace_vehicle"), SimpleNamespace(type="add_driver")])


def test_human_answer_finds_the_change_whatever_order_intake_listed_it_in():
    # truth lists C-0023's add_driver first; intake listed it second
    assert human_answer("C-0023", ["changes.1.dob"], INTAKE_ORDER_C0023) == {"changes.1.dob": "2006-05-17"}
    assert human_answer("C-0023", ["changes.1.dob"]) == {"changes.1.dob": ""}


def test_review_paths_are_matched_by_change_not_position(db_path):
    asked = ["changes.1.dob"]
    result = score_case("C-0023", db_path, Outcome(status="done"), asked, request=INTAKE_ORDER_C0023)
    assert result["review_found"]
    assert not [d for d in result["details"] if "never paused" in d or "not a review field" in d]
    wrong = score_case("C-0023", db_path, Outcome(status="done"), ["changes.0.dob"], request=INTAKE_ORDER_C0023)
    assert "never paused on changes.0.dob" in wrong["details"]
    assert "asked about changes.0.dob (not a review field)" in wrong["details"]


def test_human_answer_reads_truth():
    answers = human_answer("C-0005", ["changes.0.license_no", "changes.0.dob", "effective_date", "changes.4.dob", "x"])
    assert answers == {
        "changes.0.license_no": "007351986",
        "changes.0.dob": "1986-02-19",
        "effective_date": "2026-12-07",
        "changes.4.dob": "",
        "x": "",
    }


def run_row(escalated=False, should_escalate=False, review_expected=False, review_found=False, **fields):
    return {
        "case_id": "C-0001", "fault": "none", "accurate": True, "completed": True, "duplicates": 0, "wrong_policy_writes": 0, "cost_usd": 0.02,
        "steps": 10, "seconds": 3.0, "escalated": escalated, "should_escalate": should_escalate,
        "review_expected": review_expected, "review_found": review_found, **fields,
    }


def test_escalation_precision_and_recall():
    rows = [
        run_row(escalated=True, should_escalate=True),
        run_row(escalated=True),
        run_row(should_escalate=True),
        run_row(should_escalate=True),
        run_row(accurate=False, completed=False, duplicates=2),
        run_row(review_expected=True, review_found=True),
        run_row(review_expected=True),
    ]
    agg = aggregate(rows)
    assert agg["escalation_precision"] == 1 / 2
    assert agg["escalation_recall"] == 1 / 3
    assert agg["review_recall"] == 1 / 2
    assert agg["accuracy"] == 6 / 7 and agg["completion"] == 6 / 7
    assert agg["duplicates"] == 2
    assert agg["cost_per_case"] == pytest.approx(0.02)
    assert agg["mean_steps"] == 10 and agg["mean_seconds"] == 3.0


def graded(case_id="C-0001", k=0, model="m", ok=True, expected="verified", cost=0.0, changes=0, **fields):
    grades = dict.fromkeys(("right_policy", "correct_outcome"), True)
    if not ok:
        grades["correct_outcome"] = False
    return run_row(case_id=case_id, k=k, model=model, passed=ok, graders=grades, expected_outcome=expected,
                   cost_usd=cost, verified_changes=changes, unintended_changes=0, **fields)


def test_pass_k_counts_a_case_fault_model_only_when_all_k_runs_pass():
    rows = [
        graded(k=0), graded(k=1), graded(k=2, ok=False),
        graded("C-0002", k=0), graded("C-0002", k=1), graded("C-0002", k=2),
        graded("C-0002", k=0, model="other", ok=False),
        graded("C-0002", k=0, fault="slow"),
    ]
    assert pass_k(rows) == (2, 4)
    agg = aggregate(rows)
    assert agg["pass_k_passed"] == 2 and agg["pass_k_groups"] == 4 and agg["pass_k"] == 0.5
    assert agg["passed"] == 6 and agg["pass_at_1"] == 6 / 8


def test_correct_escalation_per_outcome_class_and_cost_per_verified_change():
    rows = [
        graded(cost=0.03, changes=2),
        graded(k=1, cost=0.01, changes=1),
        graded("C-0004", expected="escalate_rule", cost=0.02),
        graded("C-0004", k=1, expected="escalate_rule", ok=False, cost=0.02),
    ]
    agg = aggregate(rows)
    assert agg["by_outcome"] == {"verified": {"runs": 2, "correct": 2}, "escalate_rule": {"runs": 2, "correct": 1}}
    assert agg["correct_escalation"] == 3 / 4
    assert agg["cost_per_verified_change"] == pytest.approx(0.08 / 3)
    assert agg["grader_passes"]["right_policy"] == 4 and agg["grader_rates"]["correct_outcome"] == 3 / 4


def test_nothing_to_divide_is_none():
    agg = aggregate([run_row()])
    assert agg["escalation_precision"] is None
    assert agg["escalation_recall"] is None
    assert agg["review_recall"] is None


def test_policy_snapshot_reads_the_case_policy_before_and_after_a_save(tmp_path):
    db_path = tmp_path / "panel.db"
    db.reset(db_path)
    before = policy_snapshot("C-0001", db_path)
    assert before["policy"]["id"] == "LSM-2048813"
    assert before["policy"]["garaging_street"] == "4417 Pecan Hollow Dr"
    assert [d["first"] for d in before["drivers"]] == ["Dana", "Elliot"]
    save(db_path, "C-0001")
    after = policy_snapshot("C-0001", db_path)
    assert after["policy"]["garaging_street"] == "1290 Larkspur Ln"
    assert [e["type"] for e in after["endorsements"][len(before["endorsements"]):]] == ["address"]
    assert after["vehicles"] == before["vehicles"]
