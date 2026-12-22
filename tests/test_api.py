import builtins
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import app as api_app
from api.ledger import build_ledger

REPO = Path(__file__).resolve().parent.parent
FIXTURES = REPO / "tests" / "fixtures" / "api"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(api_app, "ROOT", FIXTURES)
    monkeypatch.setattr(api_app, "RESULTS_DIR", FIXTURES / "results")
    monkeypatch.setattr(api_app, "DB_PATH", tmp_path / "endorse.db")
    monkeypatch.setenv("ENDORSE_INTAKE_DIR", str(FIXTURES / "intake" / "20261219-000000"))
    monkeypatch.setenv("WORKER_MODEL", "claude-sonnet-5-5")
    return TestClient(api_app.app)


def trace_events():
    from contracts.trace import TraceEvent
    lines = (REPO / "references" / "good_trace.jsonl").read_text().splitlines()
    return [TraceEvent.model_validate_json(line).model_dump() for line in lines]


def test_health_and_runs(client):
    assert client.get("/api/health").json() == {"ok": True, "worker_model": "claude-sonnet-5-5"}
    runs = client.get("/api/runs").json()
    assert runs[0]["id"] == "run1"
    assert runs[0]["accuracy"] == {"accurate": 2, "runs": 2}
    assert runs[0]["agent"] == "endorse"


def test_case_lists(client):
    live = client.get("/api/cases").json()
    assert len(live) >= 2
    first = {c["case_id"]: c for c in live}
    assert first["C-0002"]["title"] == "Address change + add driver"
    assert first["C-0002"]["status"] == "review"
    assert first["C-0001"]["status"] == "not run"
    assert first["C-0001"]["received"] == "2026-12-14 09:42"
    ev = {c["case_id"]: c for c in client.get("/api/cases?mode=eval&run=run1").json()}
    assert set(ev) == {"C-0001", "C-0002"}
    assert ev["C-0001"]["status"] == "done"
    assert ev["C-0002"]["status"] == "review"
    assert client.get("/api/cases?mode=eval").json() == list(ev.values())


def test_case_detail_eval(client):
    body = client.get("/api/cases/C-0002?mode=eval&run=run1").json()
    assert body["email"]["subject"] == "adding my wife"
    assert body["email"]["from"] == "landon.gentry@netmail.example"
    assert body["attachments"] == [{"name": "license_josie.png", "kind": "image"}]
    assert body["low_fields"] == ["changes.1.license_no"]
    assert body["confidence_bar"] == 0.85
    assert body["run"]["outcome"] == "escalated"
    assert body["run"]["steps"] == 6
    assert body["recoveries"] == 1
    assert body["policy_before"]["policy"]["garaging_street"] == "812 Oak Hollow Dr"
    assert body["policy_after"]["endorsements"][0]["id"] == "END-7731"
    assert [r["result"] for r in body["ledger"]["rows"]] == ["Recovered", "Needs review"]
    assert body["review"] is None


def test_case_detail_live_has_no_run(client):
    body = client.get("/api/cases/C-0002").json()
    assert body["run"] is None
    assert body["policy_before"] is None and body["policy_after"] is None
    assert body["ledger"]["rows"] == []
    assert body["request"]["policy_id"] == "LSM-3778050"
    assert client.get("/api/cases/C-9999").status_code == 404


def test_confidence_bar_env(client, monkeypatch):
    monkeypatch.setenv("CONFIDENCE_BAR", "0.995")
    assert len(client.get("/api/cases/C-0002").json()["low_fields"]) == 5


def test_trace_endpoint(client):
    events = client.get("/api/cases/C-0002/trace?run=run1").json()
    assert [e["kind"] for e in events] == ["decide", "verify", "act", "recover", "verify", "escalate"]
    assert client.get("/api/cases/C-0001/trace?run=run1").json() == []


def test_ledger_on_good_trace():
    ledger = build_ledger(trace_events())
    assert ledger["paused"]
    write, paused = ledger["rows"]
    assert write["result"] == "Recovered"
    assert write["pre_check"]["text"] == "old address on file; not yet applied"
    assert write["read_back"]["ok"] and write["recovered"] == 1
    assert paused["result"] == "Needs review" and paused["action"] == "Not started"


def test_ledger_verified_and_failed():
    def ev(step, kind, ok=True, summary="", output=""):
        return {"step": step, "kind": kind, "ok": ok, "input_summary": summary, "output": output}

    clean = [ev(1, "verify"), ev(2, "act", output="click Save"), ev(3, "verify")]
    assert build_ledger(clean)["rows"][0]["result"] == "Verified"
    bad_readback = [ev(1, "verify"), ev(2, "act", output="click Save"), ev(3, "verify", ok=False)]
    assert build_ledger(bad_readback)["rows"][0]["result"] == "Failed"
    no_readback = [ev(1, "verify"), ev(2, "act", output="click Save"), ev(3, "done")]
    assert build_ledger(no_readback)["rows"][0]["result"] == "Failed"
    navigation = [ev(1, "act", output="open Drivers tab")]
    assert build_ledger(navigation)["rows"] == []


def test_attachment_served_and_traversal_blocked(client):
    ok = client.get("/api/cases/C-0002/attachments/license_josie.png")
    assert ok.status_code == 200 and ok.content[:4] == b"\x89PNG"
    for name in ("..%2Femail.txt", "..%2F..%2FC-0001%2Femail.txt", "nope.png"):
        assert client.get(f"/api/cases/C-0002/attachments/{name}").status_code == 404
    assert client.get("/api/cases/..%2F..%2Ftruth/attachments/x").status_code == 404


def test_review_approve_fix_reject(client):
    approve = client.post("/api/cases/C-0002/review", json={"action": "approve"})
    assert approve.status_code == 200
    assert approve.json()["state"] == "resumed" and approve.json()["action"] == "approve"

    fix = client.post("/api/cases/C-0002/review", json={
        "action": "fix", "fields": {"changes.1.license_no": "48170362"}, "note": "read from photo"})
    assert fix.json()["state"] == "resumed" and fix.json()["fields"] == {"changes.1.license_no": "48170362"}
    assert client.get("/api/cases/C-0002").json()["review"]["action"] == "fix"
    assert client.get("/api/cases/C-0002?mode=eval&run=run1").json()["status"] == "escalated"

    bad = client.post("/api/cases/C-0002/review", json={"action": "fix", "fields": {"changes.1.nope": "x"}})
    assert bad.status_code == 422
    assert client.post("/api/cases/C-0002/review", json={"action": "fix", "fields": {"changes.9.zip": "x"}}).status_code == 422
    assert client.post("/api/cases/C-0002/review", json={"action": "fix", "fields": {"changes.1.type": "x"}}).status_code == 422

    reject = client.post("/api/cases/C-0002/review", json={"action": "reject"})
    assert reject.json()["state"] == "rejected"
    assert client.get("/api/cases/C-0002").json()["review"]["state"] == "rejected"
    assert client.post("/api/cases/C-0002/review", json={"action": "bogus"}).status_code == 422


def test_never_opens_truth_or_other_dbs(client, monkeypatch):
    opened = []
    real_open = builtins.open
    real_read_text, real_read_bytes = Path.read_text, Path.read_bytes

    def log(path):
        opened.append(str(path))

    def spy_open(path, *a, **k):
        log(path)
        return real_open(path, *a, **k)

    def spy_text(self, *a, **k):
        log(self)
        return real_read_text(self, *a, **k)

    def spy_bytes(self, *a, **k):
        log(self)
        return real_read_bytes(self, *a, **k)

    monkeypatch.setattr(builtins, "open", spy_open)
    monkeypatch.setattr(io, "open", spy_open)
    monkeypatch.setattr(Path, "read_text", spy_text)
    monkeypatch.setattr(Path, "read_bytes", spy_bytes)

    client.get("/api/cases")
    client.get("/api/cases?mode=eval")
    client.get("/api/cases/C-0002?mode=eval&run=run1")
    client.get("/api/cases/C-0002/attachments/license_josie.png")
    client.post("/api/cases/C-0002/review", json={"action": "approve"})

    assert opened
    assert not [p for p in opened if "truth" in Path(p).parts]
    assert not [p for p in opened if p.endswith(".db") and Path(p).name != "endorse.db"]


def test_timeline_intake_first(client):
    low = client.get("/api/cases/C-0002").json()["timeline"]
    assert len(low) == 1
    assert low[0]["title"] == "Intake" and low[0]["tone"] == "needs-review"
    assert "license # at" in low[0]["summary"] and "2 changes found" in low[0]["summary"]
    clean = client.get("/api/cases/C-0001").json()["timeline"]
    assert clean[0]["tone"] == "ok" and "all fields" in clean[0]["summary"]
    assert clean[0]["time"] == "09:42:00"
    assert client.get("/api/cases/C-0003").json()["timeline"] == []


def test_timeline_eval_has_intake_then_trace(client):
    timeline = client.get("/api/cases/C-0002?mode=eval&run=run1").json()["timeline"]
    assert [t["kind"] for t in timeline] == ["intake", "decide", "verify", "act", "recover", "verify", "escalate"]
    assert timeline[-1]["title"] == "Paused for review"


def test_list_and_detail_status_agree(client):
    for row in client.get("/api/cases").json():
        assert client.get(f"/api/cases/{row['case_id']}").json()["status"] == row["status"]


def test_every_change_type_has_a_title():
    """A run with a mailing-address change (the hard set) crashed the case list with a KeyError."""
    from typing import get_args

    from contracts.change_request import Change, ChangeRequest

    union, _ = get_args(Change)
    kinds = {get_args(model.model_fields["type"].annotation)[0] for model in get_args(union)}
    assert kinds == set(api_app.TITLES)
    request = ChangeRequest.model_validate({
        "case_id": "hard_16", "policy_id": "LSM-3290035", "requester_email": "a@b.example", "effective_date": "2026-12-07",
        "changes": [{"type": "mailing_address", "street": "PO Box 6621", "city": "Corpus Christi", "state": "TX", "zip": "78466"},
                    {"type": "name_correction", "driver_first": "Wade", "driver_last": "Fuqua", "new_first": "Wade",
                     "new_last": "Fuqua", "new_suffix": "Jr."}],
        "confidence": {}, "missing": []})
    assert api_app.title_of(request, {}) == "Mailing address change + name correction"
