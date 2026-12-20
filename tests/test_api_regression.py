import builtins
import io
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from api import app as api_app
from api import routes_regression
from contracts.change_request import Change

REPO = Path(__file__).resolve().parent.parent
FIXTURES = REPO / "tests" / "fixtures" / "api"
REG = FIXTURES / "regression"


@pytest.fixture
def client(tmp_path, monkeypatch):
    shutil.copytree(REG / "cases", tmp_path / "cases")
    monkeypatch.setattr(api_app, "ROOT", FIXTURES)
    monkeypatch.setattr(api_app, "RESULTS_DIR", FIXTURES / "results")
    monkeypatch.setattr(api_app, "DB_PATH", tmp_path / "endorse.db")
    monkeypatch.setattr(api_app, "CASES_DIR", tmp_path / "cases")
    monkeypatch.setattr(routes_regression, "TRUTH_DIR", tmp_path / "truth")
    monkeypatch.setattr(routes_regression, "SEED_PATH", REG / "seed" / "policies.json")
    monkeypatch.setenv("ENDORSE_INTAKE_DIR", str(FIXTURES / "intake" / "20261219-000000"))
    c = TestClient(api_app.app)
    c.tmp = tmp_path
    return c


def truth_of(client, case_id):
    return json.loads((client.tmp / "truth" / f"reg_{case_id}.json").read_text())


def test_no_review_is_409(client):
    r = client.post("/api/cases/C-0001/save-as-test")
    assert r.status_code == 409
    assert "no reviewer action" in r.json()["detail"]


def test_approve(client):
    client.post("/api/cases/C-0001/review", json={"action": "approve"})
    r = client.post("/api/cases/C-0001/save-as-test")
    assert r.status_code == 200
    body = r.json()
    assert body["case_id"] == "reg_C-0001" and body["expected_outcome"] == "verified" and body["saved_at"]
    t = truth_of(client, "C-0001")
    assert t["expected_review_fields"] == []
    assert t["expected_effective_date"] == "2026-12-20"
    assert t["expected_policy"]["garaging_street"] == "1290 Larkspur Ln"
    assert {t["expected_policy"][k] for k in routes_regression.MAILING} == {""}
    assert t["expected_endorsement_count_delta"] == 1 and not t["should_escalate"]
    meta = json.loads((client.tmp / "cases" / "reg_C-0001" / "meta.json").read_text())
    assert meta["case_id"] == "reg_C-0001" and meta["policy_id"] == "LSM-2048813"
    assert (client.tmp / "cases" / "reg_C-0001" / "email.txt").is_file()


def test_fix_applies_reviewer_values(client):
    client.post("/api/cases/C-0002/review", json={"action": "approve", "fields": {"changes.1.license_no": "48172562"}})
    assert client.post("/api/cases/C-0002/save-as-test").json()["expected_outcome"] == "review_field"
    t = truth_of(client, "C-0002")
    assert t["expected_review_fields"] == ["changes.1.license_no"]
    assert t["expected_changes"][1]["license_no"] == "48172562"
    assert [d["license_no"] for d in t["expected_drivers"]] == ["31847726", "48172562"]
    assert list(t["expected_drivers"][1]) == list(routes_regression.DRIVER_KEYS)
    assert t["expected_policy"]["garaging_city"] == "Plano"
    assert (client.tmp / "cases" / "reg_C-0002" / "attachments" / "license_josie.png").is_file()


def test_reject(client):
    client.post("/api/cases/C-0001/review", json={"action": "reject", "note": "needs a call"})
    assert client.post("/api/cases/C-0001/save-as-test").json()["expected_outcome"] == "escalate_rule"
    t = truth_of(client, "C-0001")
    assert t["should_escalate"] and t["escalate_reason"] == "needs a call"
    assert t["expected_endorsement_count_delta"] == 0
    assert t["expected_policy"]["garaging_street"] == "1 Old St"
    assert len(t["expected_drivers"]) == 1
    client.post("/api/cases/C-0001/review", json={"action": "reject"})
    client.post("/api/cases/C-0001/save-as-test")
    assert truth_of(client, "C-0001")["escalate_reason"] == "reviewer_hand_off"


def test_truth_shape(client):
    client.post("/api/cases/C-0002/review", json={"action": "approve", "fields": {"changes.1.license_no": "48172562"}})
    client.post("/api/cases/C-0002/save-as-test")
    t = truth_of(client, "C-0002")
    template = json.loads((REPO / "templates" / "case" / "truth.json").read_text())
    assert list(t) == list(template)
    assert set(t["expected_policy"]) == set(template["expected_policy"]) | set(routes_regression.MAILING)
    for change in t["expected_changes"]:
        TypeAdapter(Change).validate_python(change)


def test_apply_changes_kinds():
    policy = json.loads((REG / "seed" / "policies.json").read_text())[0]
    out = routes_regression.apply_changes(policy, [
        {"type": "add_driver", "first": "Sam", "last": "W", "suffix": "Jr", "dob": "2000-01-01",
         "license_no": "1", "license_state": "TX", "relation": "child"},
        {"type": "name_correction", "driver_first": "Dana", "driver_last": "Whitcombe",
         "new_first": "Dana", "new_last": "Whitcombe", "new_suffix": "Sr"},
        {"type": "mailing_address", "street": "PO Box 1", "city": "Austin", "state": "TX", "zip": "78702"},
        {"type": "replace_vehicle", "old_vin": "nope", "old_year": 2019, "old_make": "Toyota", "old_model": "Camry",
         "new_vin": "V2", "year": 2024, "make": "Honda", "model": "Civic"},
        {"type": "remove_driver", "first": "dana", "last": "whitcombe"},
    ])
    assert [d["first"] for d in out["drivers"]] == ["Sam"] and out["drivers"][0]["suffix"] == "Jr"
    assert out["mailing_street"] == "PO Box 1" and out["garaging_street"] == "1 Old St"
    assert [v["vin"] for v in out["vehicles"]] == ["V2"]
    assert "mailing_street" not in policy
    plain = routes_regression.apply_changes(policy, [])
    assert [plain[k] for k in routes_regression.MAILING] == ["", "", "", ""]
    seeded = routes_regression.apply_changes({**policy, "mailing_street": "9 Box"}, [])
    assert seeded["mailing_street"] == "9 Box"


def test_idempotent(client):
    client.post("/api/cases/C-0001/review", json={"action": "approve"})
    client.post("/api/cases/C-0001/save-as-test")
    first = truth_of(client, "C-0001")
    (client.tmp / "cases" / "reg_C-0001" / "stale.txt").write_text("x")
    assert client.post("/api/cases/C-0001/save-as-test").status_code == 200
    assert truth_of(client, "C-0001") == first
    assert not (client.tmp / "cases" / "reg_C-0001" / "stale.txt").exists()
    assert client.get("/api/regression").json()["saved"] == 1


@pytest.mark.parametrize("case_id", ["..%2F..%2Fetc", "C-0001x", "reg_C-0001", "C-9999", "..", "C-0001%2F.."])
def test_bad_ids_404(client, case_id):
    assert client.post(f"/api/cases/{case_id}/save-as-test").status_code == 404


def test_regression_count(client):
    assert client.get("/api/regression").json() == {"saved": 0, "cases": []}
    for cid in ("C-0001", "C-0002"):
        client.post(f"/api/cases/{cid}/review", json={"action": "approve"})
        client.post(f"/api/cases/{cid}/save-as-test")
    body = client.get("/api/regression").json()
    assert body["saved"] == 2
    assert [c["case_id"] for c in body["cases"]] == ["reg_C-0001", "reg_C-0002"]


def test_never_reads_truth(client, monkeypatch):
    opened = []
    real_open = builtins.open
    real_read_text, real_read_bytes = Path.read_text, Path.read_bytes

    def spy_open(path, mode="r", *a, **k):
        if "w" not in mode:
            opened.append(str(path))
        return real_open(path, mode, *a, **k)

    def spy_text(self, *a, **k):
        opened.append(str(self))
        return real_read_text(self, *a, **k)

    def spy_bytes(self, *a, **k):
        opened.append(str(self))
        return real_read_bytes(self, *a, **k)

    monkeypatch.setattr(builtins, "open", spy_open)
    monkeypatch.setattr(io, "open", spy_open)
    monkeypatch.setattr(Path, "read_text", spy_text)
    monkeypatch.setattr(Path, "read_bytes", spy_bytes)
    client.post("/api/cases/C-0001/review", json={"action": "approve"})
    client.post("/api/cases/C-0001/save-as-test")
    client.post("/api/cases/C-0001/save-as-test")
    client.get("/api/regression")
    assert opened
    assert not [p for p in opened if "truth" in Path(p).parts]
    assert not [p for p in opened if p.endswith(".db") and Path(p).name != "endorse.db"]
