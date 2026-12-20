import json
import os
import time
from pathlib import Path

import pytest

from evals import run

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def out(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(run, "TRACES_DIR", tmp_path / "traces")
    monkeypatch.setattr(run, "RUNS_DIR", tmp_path / "runs")
    return tmp_path


def fake(monkeypatch, mode, *argv):
    monkeypatch.setenv("FAKE_AGENT", mode)
    return run.main(list(argv), agent_module="tests.fake_agent")


def results(out):
    [path] = (out / "results").glob("*.json")
    return json.loads(path.read_text())


def row(**fields):
    return {
        "case_id": "C-0001", "fault": "none", "accurate": True, "completed": True, "duplicates": 0,
        "wrong_policy_writes": 0, "escalated": False, "should_escalate": False, "review_expected": False,
        "review_found": False, "cost_usd": 0.0, "steps": 0, "details": [], **fields,
    }


def gone(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


def test_running_the_flow_twice_is_caught_as_duplicates(out, monkeypatch, capsys):
    assert fake(monkeypatch, "twice", "--cases", "C-0001") == 1
    lines = capsys.readouterr().out.splitlines()
    assert "accuracy 0/1" in lines and "duplicates 1" in lines
    [r] = results(out)["runs"]
    assert r["completed"] and not r["accurate"]
    assert r["duplicates"] == 1


def test_ask_human_gets_the_truth_value_and_counts_for_review_recall(out, monkeypatch):
    fake(monkeypatch, "ask", "--cases", "C-0005")
    data = results(out)
    [r] = data["runs"]
    assert json.loads(r["reason"]) == {"changes.0.license_no": "007351986", "changes.0.first": "Julian"}
    assert r["asked"] == ["changes.0.license_no", "changes.0.first"]
    assert r["review_expected"] and r["review_found"]
    assert "asked about changes.0.first (not a review field)" in r["details"]
    assert data["aggregates"]["overall"]["review_recall"] == 1.0


def test_a_run_past_the_timeout_is_killed_with_its_children(out, monkeypatch):
    start = time.monotonic()
    assert fake(monkeypatch, "sleep", "--cases", "C-0001", "--timeout", "4") == 1
    assert time.monotonic() - start < 30
    [r] = results(out)["runs"]
    assert r["status"] == "timeout" and not r["completed"]
    pid = int(Path(r["trace"]).with_suffix(".pid").read_text())
    deadline = time.monotonic() + 5
    while not gone(pid) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert gone(pid)


def test_matrix_covers_every_case_and_fault_in_the_split_with_one_intake_per_case(out, monkeypatch, capsys):
    monkeypatch.setenv("INTAKE_DRY_RUN", "1")
    fake(monkeypatch, "noop", "--agent", "endorse", "--cases", "C-0001", "C-0002,C-0003", "--split", "dev",
         "--faults", "none,slow", "--workers", "2")
    assert "intake $0.0000 for 2 cases" in capsys.readouterr().out
    data = results(out)
    assert [(r["case_id"], r["fault"]) for r in data["runs"]] == [
        ("C-0001", "none"), ("C-0001", "slow"), ("C-0003", "none"), ("C-0003", "slow"),
    ]
    assert all(r["completed"] and not r["accurate"] for r in data["runs"])
    assert list(data["aggregates"]["by_fault"]) == ["none", "slow"]
    assert data["config"]["cases"] == ["C-0001", "C-0003"] and data["config"]["split"] == "dev"
    requests = out / "runs" / data["config"]["run_id"] / "requests"
    assert sorted(p.name for p in requests.iterdir()) == ["C-0001.json", "C-0003.json"]
    md = next((out / "results").glob("*.md")).read_text()
    assert "| Agent | Accuracy | Completion | Duplicate writes | Wrong-policy writes | Escalation precision | $/case |" in md
    assert "| slow | 0/2 (0%) | 2/2 (100%) |" in md


def test_compare_flags_a_regression(out, monkeypatch, capsys):
    prev = out / "prev.json"
    prev.write_text(json.dumps({"runs": [row()]}))
    assert fake(monkeypatch, "noop", "--cases", "C-0001", "--compare", str(prev)) == 1
    output = capsys.readouterr().out
    assert "regressed: accuracy 1 -> 0 over 1 shared runs" in output
    assert "regressed: C-0001 none no longer accurate" in output


def test_compare_only_looks_at_shared_runs(out):
    prev = out / "prev.json"
    prev.write_text(json.dumps({"runs": [row(), row(case_id="C-0002", accurate=False)]}))
    assert run.compare(prev, [row(), row(case_id="C-0003", accurate=False)]) == (1, [])
    assert run.compare(prev, [row(duplicates=2)]) == (1, ["duplicates 0 -> 2 over 1 shared runs"])
    assert run.compare(prev, [row(completed=False, wrong_policy_writes=1)]) == (1, [
        "completion 1 -> 0 over 1 shared runs",
        "wrong-policy writes 0 -> 1 over 1 shared runs",
    ])


@pytest.mark.skipif((ROOT / "agent" / "baseline.py").exists(), reason="agent/baseline.py is written")
def test_unwritten_agent_gets_a_clear_message(capsys):
    assert run.main(["--agent", "baseline", "--cases", "C-0001"]) == 2
    assert capsys.readouterr().err.strip() == "agent/baseline.py isn't written yet"


def test_agent_labels_match_the_readme():
    assert run.agent_label("baseline", "claude-sonnet-5-5") == "v0 naive loop (baseline)"
    assert run.agent_label("endorse", "claude-haiku-5-5") == "Endorse · Haiku 5.5"
