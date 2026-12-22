import json
import sqlite3

import pytest

from contracts.agent import Outcome
from evals import graders
from evals.score import read_run, seed_state
from panel import db

POLICY = "LSM-2048813"
META = {"policy_id": POLICY}
OTHER = next(policy_id for policy_id in sorted(seed_state()) if policy_id != POLICY)
NEW_HOME = {"garaging_street": "1290 Larkspur Ln", "garaging_city": "Georgetown", "garaging_state": "TX",
            "garaging_zip": "78628"}
POLICY_FIELDS = ("garaging_street", "garaging_city", "garaging_state", "garaging_zip",
                 "mailing_street", "mailing_city", "mailing_state", "mailing_zip")
RAY = {"first": "Ray", "last": "Ortiz", "suffix": "Sr.", "dob": "1961-05-02", "license_no": "40417781",
       "license_state": "TX", "relation": "other"}


class Desk:
    """Writes the way PolicyDesk does: the row change, its audit row, an endorsement to close the bind."""

    def __init__(self, path):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row

    def row(self, table, row_id):
        found = self.conn.execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()
        return dict(found) if found else None

    def log(self, table, row_id, action, before, after):
        self.conn.execute(
            "INSERT INTO audit_log (ts, session_id, table_name, row_id, action, before_json, after_json) "
            "VALUES ('2026-12-14T10:00:00+00:00', 'test', ?, ?, ?, ?, ?)",
            (table, str(row_id), action, json.dumps(before) if before else None, json.dumps(after) if after else None),
        )

    def set_policy(self, policy_id=POLICY, **fields):
        before = self.row("policies", policy_id)
        sets = ", ".join(f"{name} = ?" for name in fields)
        self.conn.execute(f"UPDATE policies SET {sets} WHERE id = ?", (*fields.values(), policy_id))
        self.log("policies", policy_id, "update", before, self.row("policies", policy_id))

    def add_driver(self, policy_id=POLICY, **driver):
        cols = ", ".join(["policy_id", *driver])
        marks = ", ".join("?" for _ in range(len(driver) + 1))
        cur = self.conn.execute(f"INSERT INTO drivers ({cols}) VALUES ({marks})", (policy_id, *driver.values()))
        self.log("drivers", cur.lastrowid, "insert", None, self.row("drivers", cur.lastrowid))

    def edit_driver(self, driver_id, **fields):
        before = self.row("drivers", driver_id)
        sets = ", ".join(f"{name} = ?" for name in fields)
        self.conn.execute(f"UPDATE drivers SET {sets} WHERE id = ?", (*fields.values(), driver_id))
        self.log("drivers", driver_id, "update", before, self.row("drivers", driver_id))

    def bind(self, policy_id=POLICY, effective="2026-12-20", kind="address", status="bound", premium_after=None,
             delta=0, is_rating=1):
        before = self.row("policies", policy_id)["premium_cents"]
        number = self.conn.execute(
            "SELECT COALESCE(MAX(CAST(SUBSTR(id, 5) AS INTEGER)), 1000) + 1 FROM endorsements"
        ).fetchone()[0]
        endorsement = {
            "id": f"END-{number}", "policy_id": policy_id, "type": kind, "effective_date": effective,
            "created_at": "2026-12-14T10:00:00+00:00", "premium_before": before,
            "premium_after": before if premium_after is None else premium_after, "status": status,
            "prorated_delta_cents": delta, "is_rating": is_rating,
        }
        cols = ", ".join(endorsement)
        self.conn.execute(f"INSERT INTO endorsements ({cols}) VALUES ({', '.join('?' for _ in endorsement)})",
                          list(endorsement.values()))
        self.log("endorsements", endorsement["id"], "insert", None, endorsement)

    def raw(self, sql, *args):
        self.conn.execute(sql, args)


@pytest.fixture
def desk(tmp_path):
    path = tmp_path / "panel.db"
    db.reset(path)
    d = Desk(path)
    d.path = path
    yield d
    d.conn.close()


def run_of(desk, outcome=Outcome(status="done"), asked=()):
    desk.conn.commit()
    return read_run(desk.path, POLICY, outcome, asked)


def truth(outcome="verified", count=1, policy=None, add_drivers=(), effective="2026-12-20"):
    start = seed_state()[POLICY]
    expected_policy = {**{name: start["policy"][name] for name in POLICY_FIELDS}, **(policy or {})}
    drivers = [{k: d[k] for k in graders.DRIVER_KEYS} for d in start["drivers"]] + list(add_drivers)
    return {
        "expected_outcome": outcome,
        "should_escalate": outcome == "escalate_rule",
        "expected_effective_date": effective,
        "expected_changes": [],
        "expected_review_fields": [],
        "expected_policy": expected_policy,
        "expected_drivers": drivers,
        "expected_vehicles": [{k: v[k] for k in graders.VEHICLE_KEYS} for v in start["vehicles"]],
        "expected_endorsement_count_delta": count,
        "other_policies_untouched": True,
    }


def check(name, desk, want, **run):
    return graders.GRADERS[name](run_of(desk, **run), want, META)


def test_right_policy_passes_when_every_write_is_on_the_case_policy(desk):
    desk.set_policy(**NEW_HOME)
    desk.bind()
    assert check("right_policy", desk, truth(policy=NEW_HOME))


def test_right_policy_fails_on_a_write_to_another_policy(desk):
    desk.set_policy(**NEW_HOME)
    desk.bind()
    desk.set_policy(OTHER, garaging_zip="78628")
    assert not check("right_policy", desk, truth(policy=NEW_HOME))


def test_exact_name_matches_first_last_and_suffix(desk):
    desk.add_driver(**RAY)
    desk.bind(kind="add_driver")
    assert check("exact_name", desk, truth(add_drivers=[RAY]))


def test_exact_name_fails_when_the_suffix_is_dropped(desk):
    desk.add_driver(**{**RAY, "suffix": ""})
    desk.bind(kind="add_driver")
    run = run_of(desk)
    assert not graders.exact_name(run, truth(add_drivers=[RAY]), META)
    assert "drivers added: Ray Ortiz 1961-05-02 40417781 TX other" in graders.unintended_changes(
        run, truth(add_drivers=[RAY]), META)


def test_effective_date_ok_compares_every_new_endorsement(desk):
    desk.set_policy(**NEW_HOME)
    desk.bind(effective="2026-12-20")
    assert check("effective_date_ok", desk, truth(policy=NEW_HOME))
    desk.bind(effective="2026-12-21")
    assert not check("effective_date_ok", desk, truth(policy=NEW_HOME))


def test_premium_consistent_recomputes_the_prorated_delta_over_the_term(desk):
    desk.raw("UPDATE policies SET term_start = '2026-09-01', term_end = '2027-03-01' WHERE id = ?", POLICY)
    desk.raw("UPDATE policies SET premium_cents = 74350 WHERE id = ?", POLICY)
    # 5650 x 71 days left / 181 term days = 2216.3
    desk.bind(premium_after=80000, delta=2216)
    assert check("premium_consistent", desk, truth())


def test_premium_consistent_fails_off_by_one(desk):
    desk.raw("UPDATE policies SET term_start = '2026-09-01', term_end = '2027-03-01' WHERE id = ?", POLICY)
    desk.raw("UPDATE policies SET premium_cents = 74350 WHERE id = ?", POLICY)
    desk.bind(premium_after=80000, delta=2217)
    assert not check("premium_consistent", desk, truth())


def test_premium_consistent_without_term_fields_uses_six_months_from_the_effective_date(desk):
    desk.raw("UPDATE policies SET effective_date = '2026-08-31', term_start = '', term_end = '', premium_cents = 74350 "
             "WHERE id = ?", POLICY)
    # term 2026-08-31 .. 2027-02-28 (181 days), 70 days left: 5650 x 70 / 181 = 2185.1
    desk.bind(premium_after=80000, delta=2185)
    assert check("premium_consistent", desk, truth())
    desk.bind(premium_after=80000, delta=2186)
    assert not check("premium_consistent", desk, truth())


def test_premium_consistent_pending_and_non_rating_carry_no_delta(desk):
    desk.bind(kind="add_driver", status="pending_uw")
    desk.bind(kind="mailing_address", is_rating=0)
    assert check("premium_consistent", desk, truth())
    desk.bind(kind="add_driver", status="pending_uw", delta=5)
    assert not check("premium_consistent", desk, truth())


def test_no_unintended_changes_passes_on_exactly_the_truth_change(desk):
    desk.set_policy(**NEW_HOME, premium_cents=75100)
    desk.bind()
    assert check("no_unintended_changes", desk, truth(policy=NEW_HOME))


def test_no_unintended_changes_fails_on_a_stray_field(desk):
    desk.set_policy(**NEW_HOME, mailing_city="Austin")
    desk.bind()
    run = run_of(desk)
    assert graders.unintended_changes(run, truth(policy=NEW_HOME), META) == ["policies.mailing_city -> 'Austin'"]
    assert not graders.no_unintended_changes(run, truth(policy=NEW_HOME), META)


def test_no_unintended_changes_counts_a_stray_write_that_was_undone(desk):
    desk.set_policy(**{**NEW_HOME, "garaging_zip": "78626"})
    desk.set_policy(garaging_zip="78628")
    desk.bind()
    run = run_of(desk)
    assert graders.unintended_changes(run, truth(policy=NEW_HOME), META) == ["policies.garaging_zip -> '78626'"]


def test_no_unintended_changes_fails_on_a_driver_truth_does_not_list(desk):
    desk.set_policy(**NEW_HOME)
    desk.add_driver(**RAY)
    desk.bind(kind="combined")
    assert not check("no_unintended_changes", desk, truth(policy=NEW_HOME))


def test_no_duplicate_endorsement_passes_on_one_bind(desk):
    desk.set_policy(**NEW_HOME)
    desk.bind()
    assert check("no_duplicate_endorsement", desk, truth(policy=NEW_HOME))


def test_no_duplicate_endorsement_fails_when_the_change_is_bound_twice(desk):
    desk.set_policy(**NEW_HOME)
    desk.bind()
    desk.bind()
    run = run_of(desk)
    assert graders.count_duplicates(run.audit, run.start) == 1
    assert not graders.no_duplicate_endorsement(run, truth(policy=NEW_HOME), META)


def test_a_name_correction_edit_is_a_change_not_a_repeat(desk):
    [first, *_] = seed_state()[POLICY]["drivers"]
    desk.edit_driver(first["id"], suffix="Sr.")
    desk.bind(kind="name_correction", is_rating=0)
    assert check("no_duplicate_endorsement", desk, truth())


def test_a_second_identical_pending_endorsement_is_a_duplicate(desk):
    desk.bind(kind="add_driver", status="pending_uw")
    assert check("no_duplicate_endorsement", desk, truth(outcome="pending_uw"))
    desk.bind(kind="add_driver", status="pending_uw")
    assert not check("no_duplicate_endorsement", desk, truth(outcome="pending_uw"))


def test_correct_outcome_verified(desk):
    desk.set_policy(**NEW_HOME)
    desk.bind()
    assert check("correct_outcome", desk, truth(policy=NEW_HOME))
    assert graders.outcome_class(run_of(desk), META) == "verified"
    assert not check("correct_outcome", desk, truth(policy=NEW_HOME), outcome=Outcome(status="escalated"))


def test_correct_outcome_verified_needs_the_whole_end_state(desk):
    desk.set_policy(**NEW_HOME)
    desk.bind()
    assert not check("correct_outcome", desk, truth(policy=NEW_HOME, add_drivers=[RAY]))


def test_correct_outcome_review_field_needs_a_pause(desk):
    desk.set_policy(**NEW_HOME)
    desk.bind()
    paused = {"asked": ["changes.0.zip"]}
    assert check("correct_outcome", desk, truth("review_field", policy=NEW_HOME), **paused)
    assert not check("correct_outcome", desk, truth("review_field", policy=NEW_HOME))
    assert not check("correct_outcome", desk, truth(policy=NEW_HOME), **paused)


def test_correct_outcome_pending_uw_is_one_pending_endorsement_and_nothing_else(desk):
    desk.bind(kind="add_driver", status="pending_uw")
    assert graders.outcome_class(run_of(desk), META) == "pending_uw"
    assert check("correct_outcome", desk, truth(outcome="pending_uw"))


def test_correct_outcome_pending_uw_fails_if_the_driver_went_on_anyway(desk):
    desk.add_driver(**RAY)
    desk.bind(kind="add_driver", status="pending_uw")
    assert graders.outcome_class(run_of(desk), META) == "pending_uw"
    assert not check("correct_outcome", desk, truth(outcome="pending_uw"))


def test_correct_outcome_escalate_with_a_write_fails(desk):
    desk.set_policy(**NEW_HOME)
    desk.bind()
    escalated = {"outcome": Outcome(status="escalated")}
    assert graders.outcome_class(run_of(desk, **escalated), META) == "escalated after writing"
    assert not check("correct_outcome", desk, truth("escalate_rule", count=0), **escalated)
    assert not check("no_unintended_changes", desk, truth("escalate_rule", count=0), **escalated)


def test_correct_outcome_escalate_and_no_change_write_nothing(desk):
    escalate, no_change = truth("escalate_rule", count=0), truth("no_change", count=0)
    assert check("correct_outcome", desk, escalate, outcome=Outcome(status="escalated"))
    assert not check("correct_outcome", desk, escalate, outcome=Outcome(status="done"))
    assert check("correct_outcome", desk, no_change, outcome=Outcome(status="done"))
    assert not check("correct_outcome", desk, no_change, outcome=None)


def test_endorsements_already_on_the_policy_are_not_new(desk):
    desk.bind()
    desk.raw("DELETE FROM audit_log")
    state = run_of(desk).after
    run = graders.Run(before=state, after=state, audit=[], start={POLICY: state}, outcome=Outcome(status="done"))
    assert len(state["endorsements"]) == 1 and graders.new_endorsements(run) == []
    assert all(graders.grade(run, truth("no_change", count=0), META).values())


def test_cited_correct_rule_passes_when_truth_needs_no_rule(desk):
    assert check("cited_correct_rule", desk, truth(outcome="escalate_rule", count=0))
    assert check("cited_correct_rule", desk, {**truth(outcome="escalate_rule", count=0), "required_rules": []})


def test_cited_correct_rule_needs_every_required_section(desk):
    want = {**truth(outcome="escalate_rule", count=0), "required_rules": ["§9.1.4"]}
    desk.conn.commit()
    run = read_run(desk.path, POLICY, Outcome(status="escalated"))
    assert not graders.cited_correct_rule(run, want, META)
    run.cited = ("§4.4", "§9.1.4")
    assert graders.cited_correct_rule(run, want, META)
    run.cited = ("§9.1",)
    assert not graders.cited_correct_rule(run, {**want, "required_rules": ["§9.1.4", "§4.4"]}, META)


def test_cited_rules_come_from_decide_events_only(tmp_path):
    from contracts.trace import TraceEvent
    from evals.score import cited_rules

    trace = tmp_path / "trace.jsonl"
    events = [TraceEvent(case_id="C-0058", step=1, ts="t", kind="decide", rules=["§9.1.4", "§4.4"]),
              TraceEvent(case_id="C-0058", step=2, ts="t", kind="observe", rules=["§8.3"]),
              TraceEvent(case_id="C-0058", step=3, ts="t", kind="decide", rules=["§4.4"])]
    trace.write_text("\n".join(e.model_dump_json() for e in events) + "\nnot json\n")
    assert cited_rules(trace) == ("§4.4", "§9.1.4")
    assert cited_rules(tmp_path / "missing.jsonl") == ()
