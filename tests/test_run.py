import json
import os
import subprocess
import time
import zlib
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
    """One run per case x fault unless the test passes --k."""
    monkeypatch.setenv("FAKE_AGENT", mode)
    monkeypatch.setenv("WORKER_MODEL", "")  # load_dotenv won't override it, so a local .env can't leak in
    argv = list(argv) if "--k" in argv else ["--k", "1", *argv]
    return run.main(argv, agent_module="tests.fake_agent")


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


def test_spend_cap_stops_starting_new_runs(out, monkeypatch, capsys):
    faults = "none,popup,timeout,false_fail,false_success,stale"
    code = fake(monkeypatch, "costly", "--cases", "C-0001", "--faults", faults, "--workers", "1", "--max-spend", "2.5")
    assert code == 1
    data = results(out)
    config = data["config"]
    assert config["stopped_at_spend_cap"] and config["planned_runs"] == 6
    assert 3 <= len(data["runs"]) < 6  # the run in flight when the cap trips may still finish
    assert config["spent_usd"] >= 2.5
    assert "stopped at the spend cap" in capsys.readouterr().out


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
    assert all(r["completed"] and not r["accurate"] and not r["passed"] for r in data["runs"])
    assert all(r["outcome_class"] == "no_change" and not r["graders"]["correct_outcome"] for r in data["runs"])
    assert list(data["aggregates"]["by_fault"]) == ["none", "slow"]
    assert data["config"]["cases"] == ["C-0001", "C-0003"] and data["config"]["split"] == "dev"
    requests = out / "runs" / data["config"]["run_id"] / "requests"
    assert sorted(p.name for p in requests.iterdir()) == ["C-0001.json", "C-0003.json"]
    md = next((out / "results").glob("*.md")).read_text()
    assert "| Agent | pass@1 | pass^1 | Duplicates | Unintended changes | Correct escalation | $ / verified |" in md
    assert "| slow | 0/2 (0%) | 0/2 (0%) | 0 | 0 | 0/2 (0%) | – | 0 |" in md
    assert "| correct_outcome | 0/4 (0%) |" in md and "| right_policy | 4/4 (100%) |" in md
    assert "| verified | 0/4 (0%) |" in md


def test_k_reruns_each_case_on_a_fresh_db_with_its_own_seed(out, monkeypatch, capsys):
    seeds = []
    set_active = run.faults.set_active

    def spy(active, seed=0, db_path=None):
        seeds.append(seed)
        set_active(active, seed=seed, db_path=db_path)

    monkeypatch.setattr(run.faults, "set_active", spy)
    assert fake(monkeypatch, "noop", "--cases", "C-0010", "--k", "2") == 0
    assert "pass^2 1/1" in capsys.readouterr().out.splitlines()
    data = results(out)
    assert [r["k"] for r in data["runs"]] == [0, 1]
    assert sorted(seeds) == [zlib.crc32(b"C-0010"), zlib.crc32(b"C-0010") + 1]
    assert sorted(p.parent.name for p in (out / "runs").rglob("panel.db")) == ["C-0010-0", "C-0010-1"]
    assert data["aggregates"]["overall"]["pass_k_groups"] == 1


def test_a_case_turns_on_its_own_meta_faults_on_top_of_the_condition(out, monkeypatch):
    active = {}
    set_active = run.faults.set_active

    def spy(faults, seed=0, db_path=None):
        active[Path(db_path).parent.parent.name, Path(db_path).parent.name] = sorted(faults)
        set_active(faults, seed=seed, db_path=db_path)

    monkeypatch.setattr(run.faults, "set_active", spy)
    fake(monkeypatch, "noop", "--cases", "C-0010", "hard_19", "--faults", "none,popup")
    assert active == {
        ("none", "C-0010-0"): [], ("popup", "C-0010-0"): ["popup"],
        ("none", "hard_19-0"): ["renamed_bind"], ("popup", "hard_19-0"): ["popup", "renamed_bind"],
    }
    assert sorted(r["fault"] for r in results(out)["runs"]) == ["none", "none", "popup", "popup"]


def test_models_each_get_k_runs_and_their_own_row(out, monkeypatch):
    monkeypatch.setenv("INTAKE_DRY_RUN", "1")
    fake(monkeypatch, "noop", "--agent", "endorse", "--cases", "C-0010", "--models",
         "claude-haiku-5-5,claude-opus-5-5")
    data = results(out)
    assert [(r["model"], r["k"]) for r in data["runs"]] == [("claude-haiku-5-5", 0), ("claude-opus-5-5", 0)]
    assert list(data["aggregates"]["by_model"]) == ["claude-haiku-5-5", "claude-opus-5-5"]
    md = next((out / "results").glob("*.md")).read_text()
    assert "| Endorse · Haiku 5.5 | 1/1 (100%) | 1/1 (100%) | 0 | 0 | 1/1 (100%) | – |" in md
    assert "| Endorse · Opus 5.5 · none |" in md


def test_sets_pick_cases_by_id(tmp_path, monkeypatch):
    for name in ("C-0001", "C-0040", "C-0041", "sop_add_driver_1", "reg_C-0002", "hard_01"):
        (tmp_path / name).mkdir()
    (tmp_path / "C-0099.txt").write_text("")
    monkeypatch.setattr(run, "CASES_DIR", tmp_path)
    assert run.case_set("original") == ["C-0001", "C-0040"]
    assert run.case_set("all") == ["C-0001", "C-0040", "C-0041"]
    assert run.case_set("sop") == ["sop_add_driver_1"]
    assert run.case_set("regression") == ["reg_C-0002"]
    assert run.case_set("hard") == ["hard_01"]
    assert [run.split_of(c) for c in ("C-0041", "reg_C-0002", "sop_combined_driver_16_to_17")] == ["dev", "test", "test"]


def test_cases_and_set_together_is_an_error(capsys):
    with pytest.raises(SystemExit):
        run.main(["--cases", "C-0001", "--set", "original"])
    assert "give --cases or --set, not both" in capsys.readouterr().err


def test_panel_today_is_the_date_the_case_email_was_sent(out, monkeypatch):
    envs = []
    popen = subprocess.Popen

    def spy(cmd, *args, **kwargs):
        if "panel.app:app" in cmd:
            envs.append(kwargs["env"])
        return popen(cmd, *args, **kwargs)

    monkeypatch.setenv("PANEL_TODAY", "1999-01-01")
    monkeypatch.setattr(run.subprocess, "Popen", spy)
    fake(monkeypatch, "noop", "--cases", "C-0001", "C-0017")
    assert sorted(env["PANEL_TODAY"] for env in envs) == ["2026-12-14", "2026-12-15"]


def test_email_date_reads_the_top_date_header():
    assert run.email_date("From: a\nDate: 2026-12-14 09:42\n\nDate: 2026-01-01") == "2026-12-14"
    assert run.email_date("Date: Thu, 10 Dec 2026 19:58:00 -0600\nSubject: x\n\nhi") == "2026-12-10"
    assert run.email_date("From: a\n\nDate: 2026-12-14") == ""


def test_rows_keep_every_key_the_api_reads(out, monkeypatch):
    fake(monkeypatch, "noop", "--cases", "C-0001", "--faults", "false_success")
    [r] = results(out)["runs"]
    for key in ("case_id", "fault", "status", "accurate", "completed", "duplicates", "wrong_policy_writes", "steps",
                "cost_usd", "seconds", "trace", "policy_before", "policy_after", "reason", "asked", "details",
                "model", "k", "graders", "passed"):
        assert key in r, key
    assert r["fault"] == "false_success" and r["status"] == "done"
    assert set(r["graders"]) == set(run.graders.GRADERS)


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
