import json
import os
import shutil
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import app as api_app
from api import routes_overview

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "api"
NOW = datetime(2026, 12, 19, 15, 0).astimezone()


@pytest.fixture
def client(tmp_path, monkeypatch):
    root = tmp_path / "root"
    shutil.copytree(FIXTURES, root)
    os.utime(root / "results" / "run1.json", (NOW.timestamp() - 5 * 3600,) * 2)
    seed = tmp_path / "policies.json"
    seed.write_text(json.dumps([{"id": "LSM-3778050", "insured_name": "Landon Gentry"}]))
    monkeypatch.setattr(api_app, "ROOT", root)
    monkeypatch.setattr(api_app, "RESULTS_DIR", root / "results")
    monkeypatch.setattr(api_app, "DB_PATH", tmp_path / "endorse.db")
    monkeypatch.setattr(api_app, "SEED_PATH", seed)
    monkeypatch.setattr(routes_overview, "now", lambda: NOW)
    monkeypatch.setenv("ENDORSE_INTAKE_DIR", str(root / "intake" / "20261219-000000"))
    monkeypatch.setenv("SPEND_CAP_USD", "7")
    return TestClient(api_app.app)


def add_review(case_id, action, ts):
    with api_app.connect() as db:
        db.execute(
            "INSERT INTO reviews (case_id, action, state, fields, note, ts) VALUES (?, ?, ?, '{}', '', ?)",
            (case_id, action, "rejected" if action == "reject" else "resumed", ts),
        )


def test_numbers_from_fixture_files(client):
    body = client.get("/api/overview?range=today").json()
    assert body["handled"] == {"percent": 100, "handled": 1, "closed": 1}
    assert body["duplicates"] == {"count": 0, "run": "run1", "recoveries": 1}
    waiting = [c for c in client.get("/api/cases").json() if c["status"] == "review"]
    assert body["review"]["count"] == len(waiting) >= 1
    assert body["review"]["oldest"].endswith(" d")
    assert body["cost"] == {"usd": 0.007, "per_case": 0.0035, "cap": 7.0}
    bars = body["bars"]
    assert len(bars) == 16
    assert sum(b["done"] for b in bars) == 1 and sum(b["review"] for b in bars) == 1
    assert bars[10]["done"] == 1 and bars[14]["review"] == 1
    assert [a["text"] for a in body["activity"]] == ["C-0002 paused for review", "C-0001 done"]


def test_human_review_lowers_handled_and_shows_in_activity(client):
    add_review("C-0001", "fix", "2026-12-19T13:00:00+00:00")
    add_review("C-0002", "reject", "2026-12-19T14:30:00+00:00")
    body = client.get("/api/overview?range=today").json()
    assert body["handled"] == {"percent": 0, "handled": 0, "closed": 2}
    texts = [a["text"] for a in body["activity"]]
    assert "C-0001 fixed and approved" in texts and "C-0002 rejected" in texts


def test_ranges(client):
    old = NOW.timestamp() - 3 * 86400
    os.utime(api_app.RESULTS_DIR / "run1.json", (old, old))
    for name in ("C-0001", "C-0002"):
        trace = api_app.ROOT / "traces" / "run1" / "endorse" / "none" / f"{name}.jsonl"
        if trace.exists():
            trace.write_text(trace.read_text().replace("2026-12-19", "2026-12-16"))
    assert client.get("/api/overview?range=today").json()["cost"]["usd"] is None
    week = client.get("/api/overview?range=7d").json()
    assert week["unit"] == "day" and len(week["bars"]) == 7
    assert week["cost"]["usd"] == 0.007
    assert client.get("/api/overview?range=30d").json()["handled"]["closed"] == 1
    assert client.get("/api/overview?range=year").status_code == 422


def test_empty_data_gives_nulls_not_zeros(client, tmp_path):
    shutil.rmtree(api_app.RESULTS_DIR)
    body = client.get("/api/overview").json()
    assert body["handled"]["percent"] is None
    assert body["duplicates"] == {"count": None, "run": None, "recoveries": None}
    assert body["cost"] == {"usd": None, "per_case": None, "cap": 7.0}
    assert body["bars"] is None and body["activity"] == []


def test_status_waiting_for_agent_and_rejected(client):
    def status(case_id):
        return client.get(f"/api/cases/{case_id}").json()["status"]

    assert status("C-0002") == "review"
    add_review("C-0002", "approve", "2026-12-19T14:00:00+00:00")
    listed = {c["case_id"]: c["status"] for c in client.get("/api/cases").json()}
    assert listed["C-0002"] == status("C-0002") == "waiting for agent"
    add_review("C-0002", "reject", "2026-12-19T14:01:00+00:00")
    listed = {c["case_id"]: c["status"] for c in client.get("/api/cases").json()}
    assert listed["C-0002"] == status("C-0002") == "rejected"


def test_inbox_fields(client):
    rows = {c["case_id"]: c for c in client.get("/api/cases").json()}
    assert rows["C-0002"]["customer"] == "Landon Gentry"
    assert rows["C-0002"]["min_confidence"] == 0.62
    assert rows["C-0002"]["low_confidence"] is True
    assert rows["C-0001"]["customer"] is None and rows["C-0001"]["low_confidence"] is False


def test_eval_only_cases_stay_out_of_live_and_overview(client, tmp_path, monkeypatch):
    cases = tmp_path / "cases"
    shutil.copytree(FIXTURES.parents[2] / "data" / "cases", cases)
    shutil.copytree(cases / "C-0001", cases / "sop_x")
    monkeypatch.setattr(api_app, "CASES_DIR", cases)
    path = api_app.RESULTS_DIR / "run1.json"
    data = json.loads(path.read_text())
    data["runs"].append({**data["runs"][0], "case_id": "sop_x", "cost_usd": 9.0})
    path.write_text(json.dumps(data))
    os.utime(path, (NOW.timestamp() - 5 * 3600,) * 2)
    add_review("sop_x", "approve", "2026-12-19T13:00:00+00:00")
    assert "sop_x" not in {c["case_id"] for c in client.get("/api/cases").json()}
    assert "sop_x" in {c["case_id"] for c in client.get("/api/cases?mode=eval&run=run1").json()}
    body = client.get("/api/overview").json()
    assert body["cost"]["usd"] == 0.007
    assert body["handled"]["closed"] == 1
    assert all(a["case_id"] != "sop_x" for a in body["activity"])
