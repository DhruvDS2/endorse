import builtins
import io
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import app as core
from api import routes_evals
from evals import gen_from_sop as gen

REPO = Path(__file__).resolve().parent.parent
FIXTURES = REPO / "tests" / "fixtures" / "api"
SCRIPTED = "20261220-014802-11451d"
OLDEST_FIRST = ["base-all", "sop-run", "endorse-subset", "endorse-all", SCRIPTED]
SOP_CASES = ["sop_add_driver_happy_path", "sop_add_driver_missing_dob"]


@pytest.fixture
def root(tmp_path, monkeypatch):
    results = tmp_path / "results"
    shutil.copytree(FIXTURES / "evals" / "results", results)
    for i, name in enumerate(OLDEST_FIRST):
        os.utime(results / f"{name}.json", (1_800_000_000 + 60 * i,) * 2)
    cases = tmp_path / "data" / "cases"
    for name in ["C-0001", "C-0003", *SOP_CASES]:
        shutil.copytree(REPO / "data" / "cases" / name, cases / name)
    (cases / "reg_C-0001").mkdir()
    shutil.copytree(gen.SOPS_DIR, tmp_path / "sops")
    monkeypatch.setattr(core, "ROOT", tmp_path)
    monkeypatch.setattr(core, "RESULTS_DIR", results)
    monkeypatch.setattr(core, "CASES_DIR", cases)
    monkeypatch.setattr(core, "DB_PATH", tmp_path / "endorse.db")
    monkeypatch.setattr(routes_evals, "SOPS_DIR", tmp_path / "sops")
    monkeypatch.setattr(routes_evals, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setattr(routes_evals, "JOBS", {})
    monkeypatch.setenv("PANEL_DB", str(tmp_path / "panel.db"))
    return tmp_path


@pytest.fixture
def client(root):
    return TestClient(core.app)


def fake_command(monkeypatch, code):
    monkeypatch.setattr(routes_evals, "RUN_CMD", [sys.executable, "-c", code])


def wait_for(client, job_id):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        job = client.get(f"/api/evals/jobs/{job_id}").json()
        if job["status"] != "running":
            return job
        time.sleep(0.05)
    raise AssertionError("job never finished")


def test_summary_from_fixture_results(client):
    body = client.get("/api/evals").json()
    assert [r["id"] for r in body["runs"]] == OLDEST_FIRST[::-1]
    run = body["run"]
    assert run["id"] == "endorse-all" and run["agent"] == "endorse"
    assert (run["cases"], run["faults"], run["k"]) == (2, ["none", "false_fail"], 2)
    assert (run["passed"], run["runs"]) == (7, 8)
    assert (run["pass_k_passed"], run["pass_k_groups"]) == (3, 4)
    assert run["by_fault"] == {"none": {"passed": 4, "runs": 4}, "false_fail": {"passed": 3, "runs": 4}}
    graders = {g["name"]: (g["passes"], g["runs"]) for g in run["graders"]}
    assert graders["cited_correct_rule"] == (8, 8)
    assert graders["correct_outcome"] == (7, 8)
    assert len(graders) == 8

    rows = {r["key"]: r for r in body["rows"]}
    assert [r["key"] for r in body["rows"]] == ["baseline", "sonnet", "haiku", "opus", "regression"]
    base = rows["baseline"]
    assert base["run_id"] == "base-all" and (base["passed"], base["runs"]) == (1, 4)
    assert (base["duplicates"], base["unintended_changes"]) == (3, 1)
    assert base["by_fault"] == {"none": {"passed": 1, "runs": 2}, "false_fail": {"passed": 0, "runs": 2}}
    assert rows["sonnet"]["run_id"] == "endorse-all" and rows["sonnet"]["k"] == 2
    assert rows["haiku"]["model"] == "claude-haiku-5-5" and rows["haiku"]["passed"] == 1
    assert rows["opus"]["model"] == "claude-opus-5-5" and rows["opus"]["passed"] == 2
    assert rows["opus"]["cost_per_verified_change"] == pytest.approx(0.05)
    assert rows["regression"] == {"key": "regression", "run_id": None}
    assert body["regression_saved"] == 1
    assert body["faults"] == ["none", "slow", "popup", "timeout", "false_fail", "false_success"]


def test_run_picker_and_unknown_run(client):
    run = client.get(f"/api/evals?run={SCRIPTED}").json()["run"]
    assert run["agent"] == "scripted" and run["set"] == "listed" and run["k"] == 3
    assert [g["name"] for g in run["graders"]][0] == "right_policy"
    assert all((g["passes"], g["runs"]) == (3, 3) for g in run["graders"])
    assert client.get("/api/evals?run=nope").status_code == 404


def test_no_runs_gives_nulls(client, root):
    shutil.rmtree(root / "results")
    body = client.get("/api/evals").json()
    assert body["runs"] == [] and body["run"] is None
    assert all(r["run_id"] is None for r in body["rows"])
    sops = client.get("/api/sops").json()
    assert sops["run_id"] is None
    assert all(s["ran"] == 0 for s in sops["sops"])


def test_old_results_without_numbers_are_null(client, root):
    for path in (root / "results").iterdir():
        path.unlink()
    shutil.copy(FIXTURES / "results" / "run1.json", root / "results" / "run1.json")
    run = client.get("/api/evals").json()["run"]
    assert run["id"] == "run1"
    assert run["passed"] is None and run["pass_k_passed"] is None and run["cost_per_verified_change"] is None
    assert run["graders"] == []


def test_job_runs_fake_command(client, monkeypatch):
    fake_command(monkeypatch, "print('C-0001 none k0 PASS'); print('results results/fake-run.json (+ .md)')")
    started = client.post("/api/evals/run", json={"agent": "scripted", "cases": ["C-0001"], "k": 1,
                                                   "faults": ["popup", "false_success"]})
    assert started.status_code == 200
    job = wait_for(client, started.json()["id"])
    assert job["status"] == "finished" and job["run_id"] == "fake-run" and job["exit_code"] == 0
    assert job["tail"][0] == "C-0001 none k0 PASS"
    assert job["args"] == ["--agent", "scripted", "--k", "1", "--split", "all", "--faults", "popup,false_success",
                           "--cases", "C-0001"]
    assert [j["id"] for j in client.get("/api/evals/jobs").json()] == [job["id"]]
    assert client.get("/api/evals/jobs/nope").status_code == 404


def test_no_paid_run_without_confirm(client, monkeypatch):
    def no_launch(*a, **k):
        raise AssertionError("launched a paid run")

    monkeypatch.setattr(subprocess, "Popen", no_launch)
    for agent in ("endorse", "baseline"):
        res = client.post("/api/evals/run", json={"agent": agent, "models": ["claude-sonnet-5-5"], "set": "all"})
        assert res.status_code == 400 and "confirm_paid" in res.json()["detail"]
    assert client.get("/api/evals/jobs").json() == []


def test_confirmed_run_shows_why_it_failed(client, monkeypatch):
    fake_command(monkeypatch, "import sys; print('agent/loop.py isn\\'t written yet', file=sys.stderr); sys.exit(2)")
    res = client.post("/api/evals/run", json={"agent": "endorse", "models": ["claude-sonnet-5-5"], "set": "original",
                                              "confirm_paid": True})
    job = wait_for(client, res.json()["id"])
    assert job["status"] == "failed" and job["exit_code"] == 2 and job["run_id"] is None
    assert job["message"] == "agent/loop.py isn't written yet"
    assert job["args"][-2:] == ["--set", "original"]


def test_job_validation_and_one_at_a_time(client, monkeypatch):
    bad = [{"faults": ["meteor"]}, {"cases": ["C-9999"]}, {"cases": ["C-0001"], "set": "all"},
           {"agent": "robot"}, {"k": 0}, {"models": ["claude sonnet"]}, {"set": "most"}]
    for body in bad:
        assert client.post("/api/evals/run", json=body).status_code == 422, body
    fake_command(monkeypatch, "import time; time.sleep(30)")
    first = client.post("/api/evals/run", json={"cases": ["C-0001"], "k": 1})
    assert first.status_code == 200
    try:
        assert client.post("/api/evals/run", json={"cases": ["C-0001"], "k": 1}).status_code == 409
    finally:
        routes_evals.JOBS[first.json()["id"]]["proc"].kill()
        routes_evals.JOBS[first.json()["id"]]["proc"].wait()


def test_sop_list_and_detail(client, root):
    body = client.get("/api/sops").json()
    assert body["run_id"] == "sop-run"
    sops = {s["name"]: s for s in body["sops"]}
    assert sorted(sops) == ["add_driver", "address_change", "combined", "remove_driver", "replace_vehicle"]
    for name, sop in sops.items():
        assert sop["rules"] == len(gen.rules(name, sops_dir=root / "sops"))
    assert sops["add_driver"]["title"] == "Add driver"
    assert (sops["add_driver"]["tests"], sops["add_driver"]["ran"], sops["add_driver"]["passed"]) == (2, 2, 1)
    assert sops["combined"]["tests"] == 0

    sop = client.get("/api/sops/add_driver").json()
    assert sop["text"] == (root / "sops" / "add_driver.md").read_text()
    assert sop["path"] == "sops/add_driver.md"
    rows = {r["rule"]: r for r in sop["test_rows"]}
    assert len(rows) == sop["rules"] + 1
    assert rows["happy_path"]["outcome"] == "verified" and rows["happy_path"]["last_run"]["passed"] is True
    assert rows["happy_path"]["example"].startswith("Please add my")
    missing = rows["missing_dob"]
    assert missing["case_id"] == "sop_add_driver_missing_dob" and missing["outcome"] == "review_field"
    assert missing["last_run"] == {"passed": False, "runs": 1}
    assert "birth" in missing["when"]
    assert rows["driver_under_16"]["case_id"] is None and rows["driver_under_16"]["last_run"] is None
    assert client.get("/api/sops/nope").status_code == 404


def test_sop_put_validation(client, root, monkeypatch):
    monkeypatch.setattr(gen, "generate", lambda **k: pytest.fail("generated tests for a bad SOP"))
    original = (root / "sops" / "add_driver.md").read_text()
    assert client.put("/api/sops/nope", json={"text": original}).status_code == 404
    assert client.put("/api/sops/..%2Fsecrets", json={"text": original}).status_code == 404
    bad = [
        "---\nsop: add_driver\nrules: [unclosed\n---\n# SOP\n",
        "no front matter here\n",
        original.replace("sop: add_driver", "sop: remove_driver", 1),
        original.replace("outcome: escalate_rule", "outcome: shrug", 1),
        "---\nsop: add_driver\nrules: 5\n---\n# SOP\n",
        "---\nsop: add_driver\nrules: []\n---\n# SOP\n",
        original.split("\n---\n")[0] + "\n---\n",
    ]
    for text in bad:
        res = client.put("/api/sops/add_driver", json={"text": text})
        assert res.status_code == 422, text
    assert (root / "sops" / "add_driver.md").read_text() == original


def test_sop_put_writes_and_regenerates(client, root, monkeypatch):
    calls = []

    def fake_generate(sops, sops_dir, data_dir):
        calls.append((sops, Path(sops_dir), Path(data_dir)))
        return [gen.case_id("add_driver", r["id"]) for r in gen.rules("add_driver", sops_dir=sops_dir)]

    monkeypatch.setattr(gen, "generate", fake_generate)
    path = root / "sops" / "add_driver.md"
    text = path.read_text().replace(
        "  - {id: missing_dob,",
        '  - {id: no_license_state, when: "the license state is missing", outcome: review_field}\n'
        "  - {id: missing_dob,", 1)
    res = client.put("/api/sops/add_driver", json={"text": text})
    assert res.status_code == 200
    assert path.read_text() == text
    assert calls == [(["add_driver"], root / "sops", root / "data")]
    assert "sop_add_driver_no_license_state" in res.json()["case_ids"]
    assert res.json()["rules"] == len(gen.rules("add_driver", sops_dir=root / "sops"))
    assert (REPO / "sops" / "add_driver.md").read_text() != text


def test_sop_put_rolls_back_when_generation_fails(client, root, monkeypatch):
    def broken(**k):
        raise RuntimeError("seed file missing")

    monkeypatch.setattr(gen, "generate", broken)
    path = root / "sops" / "add_driver.md"
    original = path.read_text()
    res = client.put("/api/sops/add_driver", json={"text": original.replace("Re-rate.", "Re-rate now.")})
    assert res.status_code == 422 and "seed file missing" in res.json()["detail"]
    assert path.read_text() == original


def test_faults_round_trip(client, root):
    body = client.get("/api/faults").json()
    assert body["active"] == []
    assert body["available"] == ["slow", "popup", "timeout", "false_fail", "stale", "false_success", "renamed_bind",
                                 "paged_drivers"]
    assert [c["case_id"] for c in body["cases"]] == ["C-0001", "C-0003"]
    assert body["cases"][0]["title"] == "Address change"
    last = body["last_run"]
    assert last["id"] == SCRIPTED and last["case_id"] == "C-0001"
    assert [(r["fault"], r["k"], r["passed"], r["recoveries"]) for r in last["rows"]] == [
        ("none", 0, True, 0), ("none", 1, True, 0), ("none", 2, True, 0)]

    res = client.put("/api/faults", json={"faults": ["false_success", "popup"], "seed": 7})
    assert res.status_code == 200 and res.json()["active"] == ["popup", "false_success"]
    assert client.get("/api/faults").json()["active"] == ["popup", "false_success"]
    assert client.put("/api/faults", json={"faults": ["meteor"]}).status_code == 422
    assert client.put("/api/faults", json={"faults": []}).json()["active"] == []
    assert (root / "panel.db.faults.json").exists() and not (root / "panel.db").exists()


def test_never_opens_truth_or_a_db(client, monkeypatch):
    opened = []
    real_open, real_io_open = builtins.open, io.open
    real_read_text, real_read_bytes = Path.read_text, Path.read_bytes

    def spy_open(path, *a, **k):
        opened.append(str(path))
        return real_open(path, *a, **k)

    def spy_io_open(path, *a, **k):
        opened.append(str(path))
        return real_io_open(path, *a, **k)

    def spy_text(self, *a, **k):
        opened.append(str(self))
        return real_read_text(self, *a, **k)

    def spy_bytes(self, *a, **k):
        opened.append(str(self))
        return real_read_bytes(self, *a, **k)

    def spy_connect(path, *a, **k):
        opened.append(str(path))
        raise AssertionError(f"opened a database: {path}")

    monkeypatch.setattr(builtins, "open", spy_open)
    monkeypatch.setattr(io, "open", spy_io_open)
    monkeypatch.setattr(Path, "read_text", spy_text)
    monkeypatch.setattr(Path, "read_bytes", spy_bytes)
    monkeypatch.setattr(sqlite3, "connect", spy_connect)
    monkeypatch.setattr(gen, "generate", lambda **k: [])
    fake_command(monkeypatch, "print('results results/x.json')")

    client.get("/api/evals")
    client.get(f"/api/evals?run={SCRIPTED}")
    client.get("/api/sops")
    text = client.get("/api/sops/add_driver").json()["text"]
    client.put("/api/sops/add_driver", json={"text": text})
    client.get("/api/faults")
    client.put("/api/faults", json={"faults": ["slow"]})
    job = client.post("/api/evals/run", json={"cases": ["C-0001"], "k": 1}).json()
    wait_for(client, job["id"])

    assert opened
    assert not [p for p in opened if "truth" in Path(p).parts]
    assert not [p for p in opened if p.endswith(".db")]
