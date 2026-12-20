import json
import shutil
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import app as api_app
from api.ledger import build_ledger

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "api"
OBSERVE = {
    "case_id": "C-0001", "step": 1, "ts": "2026-12-19T15:00:00", "kind": "observe",
    "input_summary": "policy page", "output": 'form "Address"\n  button "Bind & Issue"',
}


def event(step, kind, summary="", output="", ok=True):
    return {"case_id": "C-0001", "step": step, "ts": f"2026-12-19T15:00:{step:02d}", "kind": kind,
            "input_summary": summary, "output": output, "ok": ok}


@pytest.fixture
def client(tmp_path, monkeypatch):
    results = tmp_path / "results"
    shutil.copytree(FIXTURES / "results", results)
    shutil.copytree(FIXTURES / "traces", tmp_path / "traces")
    shutil.copytree(FIXTURES / "intake", tmp_path / "intake")
    data = json.loads((results / "run1.json").read_text())
    data["config"]["run_id"] = "run2"
    data["config"]["model"] = "other-model"
    data["runs"][0]["trace"] = "traces/run2/C-0001.jsonl"
    (tmp_path / "traces" / "run2").mkdir()
    (tmp_path / "traces" / "run2" / "C-0001.jsonl").write_text(
        "\n".join(json.dumps(e) for e in (OBSERVE, event(2, "decide", "plan"))) + "\n"
    )
    (results / "run2.json").write_text(json.dumps(data))
    monkeypatch.setattr(api_app, "ROOT", tmp_path)
    monkeypatch.setattr(api_app, "RESULTS_DIR", results)
    monkeypatch.setattr(api_app, "DB_PATH", tmp_path / "endorse.db")
    monkeypatch.setenv("ENDORSE_INTAKE_DIR", str(tmp_path / "intake" / "20261219-000000"))
    return TestClient(api_app.app)


def test_queue_order_chips_counts(client):
    body = client.get("/api/review-queue").json()
    waiting = body["waiting"]
    assert [w["case_id"] for w in waiting] == sorted((w["case_id"] for w in waiting), key=lambda i: next(
        w["received"] for w in waiting if w["case_id"] == i))
    c2 = next(w for w in waiting if w["case_id"] == "C-0002")
    assert c2["type"] == "missing_field"
    assert c2["title"] == "Address change + add driver"
    assert c2["reason"] == "license number needs review"
    assert c2["customer"] == "Landon Gentry"
    assert c2["partly_done"] is True
    assert c2["waiting_seconds"] > 0
    assert body["partly_done"] == sum(w["partly_done"] for w in waiting)
    assert body["regression"] == {"saved": 0, "passing": None}
    assert body["median_clear_seconds"] is None


def test_queue_rule_block_and_regression(client, tmp_path, monkeypatch):
    cases = tmp_path / "cases"
    (cases / "reg_001").mkdir(parents=True)
    (cases / "reg_002").mkdir()
    (cases / "C-0007").mkdir()
    (cases / "C-0007" / "email.txt").write_text("From: a@b.example\nDate: 2026-12-01 08:00\n\nhi")
    monkeypatch.setattr(api_app, "CASES_DIR", cases)
    reg = json.loads((tmp_path / "results" / "run1.json").read_text())
    reg["config"].update(run_id="reg1", set="regression")
    reg["aggregates"]["overall"] = {"runs": 2, "accurate": 1}
    (tmp_path / "results" / "reg1.json").write_text(json.dumps(reg))
    request = json.loads((tmp_path / "intake" / "20261219-000000" / "C-0001.json").read_text())
    request["case_id"] = "C-0007"
    (tmp_path / "intake" / "20261219-000000" / "C-0007.json").write_text(json.dumps(request))
    reg["runs"] = [{**reg["runs"][1], "case_id": "C-0007", "reason": "out of state"}]
    reg["config"]["run_id"] = "zz"
    reg["config"]["set"] = ""
    reg["config"]["cases"] = ["C-0007"]
    (tmp_path / "results" / "zz.json").write_text(json.dumps(reg))
    os.utime(tmp_path / "results" / "zz.json", (9999999999, 9999999999))
    body = client.get("/api/review-queue").json()
    assert body["regression"] == {"saved": 2, "passing": {"accurate": 1, "runs": 2}}
    assert [(w["case_id"], w["type"]) for w in body["waiting"]] == [("C-0007", "rule_block")]


def test_median_time_from_reviews(client):
    client.post("/api/cases/C-0002/review", json={"action": "reject"})
    body = client.get("/api/review-queue").json()
    assert body["median_clear_seconds"] > 0
    assert body["waiting"] == [] or all(w["case_id"] != "C-0002" for w in body["waiting"])


def test_runs_list(client):
    rows = client.get("/api/traces").json()
    keys = [(r["run_id"], r["case_id"]) for r in rows]
    assert set(keys) == {("run1", "C-0001"), ("run1", "C-0002"), ("run2", "C-0001"), ("run2", "C-0002")}
    one = next(r for r in rows if r["run_id"] == "run2" and r["case_id"] == "C-0001")
    assert one["model"] == "other-model" and one["fault"] == "none" and one["k"] == 0


def test_events_endpoint(client):
    body = client.get("/api/traces/run2/C-0001?fault=none&k=0").json()
    assert [e["kind"] for e in body["events"]] == ["observe", "decide"]
    assert body["events"][0]["output"].startswith('form "Address"')
    assert body["recoveries"] == 0
    full = client.get("/api/traces/run1/C-0002").json()
    assert full["recoveries"] == 1 and len(full["events"]) == 6
    assert full["title"] == "Address change + add driver"
    assert client.get("/api/traces/run1/C-0002?k=3").status_code == 404
    assert client.get("/api/traces/run1/C-0002?fault=popup").status_code == 404


def test_path_traversal_blocked(client, tmp_path):
    (tmp_path.parent / "outside.jsonl").write_text(json.dumps(OBSERVE) + "\n")
    path = tmp_path / "results" / "run2.json"
    data = json.loads(path.read_text())
    data["runs"][0]["trace"] = "../outside.jsonl"
    path.write_text(json.dumps(data))
    assert client.get("/api/traces/run2/C-0001").json()["events"] == []
    assert client.get("/api/traces/..%2F..%2Fetc/C-0001").status_code == 404
    assert client.get("/api/traces/run1/..%2Fx").status_code == 404


def test_bind_counts_as_write():
    events = [
        event(1, "verify", "pre-check"),
        event(2, "act", "click Bind & Issue", "form submitted"),
        event(3, "verify", "read-back", "matches"),
    ]
    rows = build_ledger(events)["rows"]
    assert [r["result"] for r in rows] == ["Verified"]
    assert build_ledger([event(1, "act", "open tab", "navigated")])["rows"] == []
