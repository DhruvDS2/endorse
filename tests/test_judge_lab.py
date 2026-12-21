import json
import sqlite3
from pathlib import Path

import pytest

from agent.judge import Judge
from agent.models import Call
from evals import judge_lab

REQUESTS = Path(__file__).parent / "fixtures" / "judge_lab" / "requests"


class Log:
    def __init__(self):
        self.events = []

    def log(self, kind, summary, output="", **_):
        self.events.append((kind, summary, output))


@pytest.fixture
def out(tmp_path, monkeypatch):
    monkeypatch.setattr(judge_lab, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(judge_lab, "TRACES_DIR", tmp_path / "traces")
    monkeypatch.setattr(judge_lab, "RUNS_DIR", tmp_path / "runs")
    return tmp_path


def test_fake_llm_says_no_pair_is_the_same_and_records_the_call():
    llm = judge_lab.LabLLM()
    fuzzy = {"garaging_street": {"want": "1290 Larkspur Ln", "got": "1290 Larkspur Lane"},
             "garaging_city": {"want": "Georgetown", "got": "georgetown tx"}}
    assert Judge(None, None, llm, Log()).all_same(fuzzy) is False
    [call] = llm.calls
    assert call["tools"] == ["same_value"]
    assert call["answer"] == {"answers": [{"field": "garaging_street", "same": False},
                                          {"field": "garaging_city", "same": False}]}
    assert llm.model == "fake"


def test_fake_llm_gives_no_answer_to_a_tool_it_doesnt_know():
    call = judge_lab.LabLLM().complete("sys", [{"role": "user", "content": "x"}], [{"name": "decision"}])
    assert (call.name, call.args) == ("", {})


def test_real_llm_is_asked_and_still_recorded():
    class Real:
        model = "claude-test"

        def complete(self, system, messages, tools, max_tokens=1024):
            return Call("same_value", {"answers": [{"field": "garaging_street", "same": True}]}, cost_usd=0.001)

    llm = judge_lab.LabLLM(Real())
    assert Judge(None, None, llm, Log()).all_same({"garaging_street": {"want": "A Ln", "got": "A Lane"}})
    assert llm.model == "claude-test" and llm.calls[0]["cost_usd"] == 0.001


class CurrentJudge:
    def audit(self, request, before, status, bound_ids):
        self.got = (status, bound_ids, {})
        return "verdict"


class PatchedJudge:
    def audit(self, request, before, status, bound_ids, rules=(), reason=""):
        self.got = (status, bound_ids, {"rules": rules, "reason": reason})
        return "verdict"


class OtherNameJudge:
    def audit(self, request, before, status, bound_ids, rule_ids=None):
        self.got = (status, bound_ids, {"rule_ids": rule_ids})
        return "verdict"


@pytest.mark.parametrize("judge, param, extra", [
    (CurrentJudge(), "", {}),
    (PatchedJudge(), "rules", {"rules": ["target_not_found"], "reason": "vehicle gone"}),
    (OtherNameJudge(), "rule_ids", {"rule_ids": ["target_not_found"]}),
])
def test_rule_ids_reach_audit_only_when_it_takes_them(judge, param, extra):
    claim = judge_lab.Claim("escalated", [], "vehicle gone", ["target_not_found"])
    assert judge_lab.audit(judge, None, {}, claim) == ("verdict", param)
    assert judge.got == ("escalated", [], extra)


def test_the_matrix_covers_every_control_and_defect():
    kinds = {s.kind for s in judge_lab.SCENARIOS}
    assert kinds == set(judge_lab.CONTROLS) | set(judge_lab.DEFECTS)
    assert set(judge_lab.PLANT) == kinds
    ids = [s.id for s in judge_lab.SCENARIOS]
    assert len(ids) == len(set(ids))
    assert {s.case_id for s in judge_lab.SCENARIOS if s.kind == "escalation_with_rule"} == set(judge_lab.RULE_ESCALATIONS)


def test_formatting_and_typo_helpers():
    assert judge_lab.restyle("1290 Larkspur Ln") == "1290 Larkspur Lane"
    assert judge_lab.restyle("4512 Cottonwood Bend Dr NE") == "4512 Cottonwood Bend Drive NE"
    assert judge_lab.restyle("18 Pebble Creek Cove") == "18 Pebble Creek Cv"
    with pytest.raises(judge_lab.SetupError):
        judge_lab.restyle("77 Camino Encantado")
    assert judge_lab.other_zip("78628") == "78629"
    assert judge_lab.other_zip("72209") == "72200"
    assert judge_lab.other_city("TX", "Georgetown") != "Georgetown"


def test_shifted_date_stays_inside_the_30_day_window():
    assert judge_lab.shifted_date("2026-12-20", "2026-12-14") == "2026-12-21"
    assert judge_lab.shifted_date("2027-01-13", "2026-12-14") == "2027-01-12"


def row(kind, verdict, llm_calls=(), error=""):
    s = next(s for s in judge_lab.SCENARIOS if s.kind == kind)
    return {"id": f"{s.id}-{verdict}", "kind": kind, "type": s.type, "verdict": verdict, "llm_calls": list(llm_calls),
            "error": error}


def test_summary_rates():
    rows = [
        row("wrong_city", "FAIL", [{}]), row("wrong_zip", "UNSURE"), row("escalation_no_rule", "PASS"),
        row("extra_endorsement", "PASS"), row("clean", "PASS"), row("formatting", "FAIL", [{}]),
        row("escalation_with_rule", "UNSURE"), row("clean", "", error="SetupError: no"),
    ]
    summary = judge_lab.summarize(rows)
    assert (summary["caught"], summary["defects"], summary["catch_rate"]) == (2, 4, 0.5)
    assert (summary["defects_failed"], summary["fail_share"]) == (1, 0.25)
    assert (summary["false_alarms"], summary["controls"], summary["false_alarm_rate"]) == (1, 3, 0.3333)
    assert summary["errors"] == 1 and summary["llm_settled"] == 2
    assert summary["missed"] == ["escalation_no_rule-C-0009-PASS", "extra_endorsement-C-0007-split-PASS"]
    assert summary["by_kind"]["clean"] == {"type": "control", "runs": 1, "FAIL": 0, "UNSURE": 0, "PASS": 1}


def test_unknown_scenario_is_refused(out):
    with pytest.raises(SystemExit):
        judge_lab.main(["--only", "nope", "--requests", str(REQUESTS)])


def test_missing_request_stops_before_any_panel(out, capsys):
    assert judge_lab.main(["--cases", "C-0006", "--requests", str(REQUESTS)]) == 2
    assert "no request for C-0006" in capsys.readouterr().err


def test_planted_scenarios_on_a_real_panel(out, capsys):
    only = "clean,formatting,duplicate_driver,claimed_endorsement_missing,extra_endorsement"
    assert judge_lab.main(["--cases", "C-0001,C-0002", "--only", only, "--requests", str(REQUESTS)]) == 0
    [path] = (out / "results").glob("judge-lab-*.json")
    data = json.loads(path.read_text())
    rows = {r["id"]: r for r in data["scenarios"]}
    assert set(rows) == {"clean-C-0001", "clean-C-0002", "formatting-C-0001", "duplicate_driver-C-0002",
                         "claimed_endorsement_missing-C-0002-nothing_written", "extra_endorsement-C-0001-twice"}
    assert not any(r["error"] for r in rows.values())
    assert data["config"]["llm"] == "fake" and data["config"]["spent_usd"] == 0.0

    assert rows["clean-C-0001"]["verdict"] == rows["clean-C-0002"]["verdict"] == "PASS"
    assert rows["clean-C-0001"]["claim"] == {"status": "done", "bound_ids": ["END-1204"], "reason": "END-1204 BOUND",
                                             "rules": []}
    fmt = rows["formatting-C-0001"]
    assert fmt["planted"] == "street written '1290 Larkspur Lane' (asked '1290 Larkspur Ln')"
    assert [c["answer"] for c in fmt["llm_calls"]] == [{"answers": [{"field": "garaging_street", "same": False}]}]
    assert fmt["verdict"] == "FAIL"
    assert rows["duplicate_driver-C-0002"]["verdict"] == "FAIL"
    assert "drivers" in rows["duplicate_driver-C-0002"]["problems"]
    assert rows["claimed_endorsement_missing-C-0002-nothing_written"]["verdict"] == "FAIL"

    twice = rows["extra_endorsement-C-0001-twice"]
    assert twice["claim"]["bound_ids"] == ["END-1204", "END-1205"]
    with sqlite3.connect(out / "runs" / f"judge-lab-{data['config']['run_id']}" / twice["id"] / "panel.db") as conn:
        found = conn.execute("SELECT id FROM endorsements WHERE policy_id = 'LSM-2048813' ORDER BY id").fetchall()
    assert [r[0] for r in found][-2:] == ["END-1204", "END-1205"]

    summary = data["summary"]
    assert summary["defects"] == 3 and summary["controls"] == 3
    report = path.with_suffix(".md").read_text()
    assert "| formatting-C-0001 |" in report and "Catch rate" in report
    assert "catch rate" in capsys.readouterr().out
