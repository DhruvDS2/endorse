import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from evals.score import score_intake
from intake import Spend, SpendCapExceeded, extract, needs_review
from intake.extract import vin_ok

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "intake"
C1 = ROOT / "data" / "cases" / "C-0001"
VALID_VIN = "1HGCM82633A004352"


class FakeClient:
    def __init__(self, data):
        self.data = data
        self.calls = []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        block = SimpleNamespace(type="tool_use", input=self.data)
        return SimpleNamespace(content=[block], usage=SimpleNamespace(input_tokens=1000, output_tokens=300))


ADDRESS = {
    "policy_id": "LSM 2048813",
    "requester_email": "dana.whitcombe@mailbox.example",
    "effective_date": "2026-12-20",
    "changes": [{"type": "address", "street": "1290 Larkspur Ln", "city": "Georgetown", "state": "tx", "zip": "78628"}],
    "confidence": {
        "policy_id": 0.99, "requester_email": 0.99, "effective_date": 0.95,
        "changes.0.street": 0.97, "changes.0.city": 0.98, "changes.0.state": 0.99, "changes.0.zip": 0.99,
    },
    "missing": [],
    "notes": "",
}


def test_c0001_canned_response():
    request = extract(C1, client=FakeClient(ADDRESS), spend=Spend(5))
    assert request.case_id == "C-0001"
    assert request.policy_id == "LSM-2048813"
    assert request.effective_date == "2026-12-20"
    assert request.changes[0].type == "address"
    assert request.changes[0].state == "TX"
    assert request.confidence["changes.0.zip"] == 0.99
    assert needs_review(request) == []


def test_relative_date_and_default_date():
    data = {**ADDRESS, "effective_date": ""}
    request = extract(C1, client=FakeClient(data), spend=Spend(5))
    assert request.effective_date == "2026-12-14"

    case = FIXTURES / "cases" / "C-9001"
    driver = {
        "policy_id": "pol# 2048813", "requester_email": "sam.rivera@mailbox.example",
        "effective_date": "2026-12-21",
        "changes": [{"type": "add_driver", "first": "Leo", "last": "Rivera", "dob": "", "license_no": "5521",
                     "license_state": "TX", "relation": "child"}],
        "confidence": {"changes.0.license_no": 0.4},
        "missing": ["changes.0.dob"],
    }
    client = FakeClient(driver)
    request = extract(case, client=client, spend=Spend(5))
    assert request.policy_id == "LSM-2048813"
    assert "2026-12-14" in json.dumps(client.calls[0]["messages"])
    assert "Date header" in client.calls[0]["system"]


def test_missing_dob_in_missing_and_review():
    driver = {
        "policy_id": "LSM-2048813", "requester_email": "a@b.example", "effective_date": "2026-12-21",
        "changes": [{"type": "add_driver", "first": "Leo", "last": "Rivera", "license_no": "5521",
                     "license_state": "TX", "relation": "child"}],
        "confidence": {p: 0.95 for p in ("policy_id", "requester_email", "effective_date")},
        "missing": [],
    }
    request = extract(FIXTURES / "cases" / "C-9001", client=FakeClient(driver), spend=Spend(5))
    assert request.changes[0].dob == ""
    assert "changes.0.dob" in request.missing
    assert "changes.0.dob" in needs_review(request)


def test_bad_vin_check_digit_lowers_confidence():
    assert vin_ok(VALID_VIN)
    assert not vin_ok("1HGCM82643A004352")
    swap = {
        "policy_id": "LSM-2048813", "requester_email": "a@b.example", "effective_date": "2026-12-20",
        "changes": [{"type": "replace_vehicle", "old_vin": VALID_VIN, "new_vin": "1HGCM82643A004352",
                     "year": 2022, "make": "Honda", "model": "Accord"}],
        "confidence": {"policy_id": 0.95, "requester_email": 0.95, "effective_date": 0.95, "changes.0.old_vin": 0.95, "changes.0.new_vin": 0.95, "changes.0.year": 0.9,
                       "changes.0.make": 0.9, "changes.0.model": 0.9},
        "missing": [],
    }
    request = extract(C1, client=FakeClient(swap), spend=Spend(5))
    assert request.confidence["changes.0.old_vin"] == 0.95
    assert request.confidence["changes.0.new_vin"] <= 0.4
    assert needs_review(request) == ["changes.0.new_vin"]


SWAP_PATHS = ("policy_id", "requester_email", "effective_date", "changes.0.old_vin", "changes.0.old_year",
              "changes.0.old_make", "changes.0.old_model", "changes.0.new_vin", "changes.0.year", "changes.0.make",
              "changes.0.model")
SWAP = {
    "policy_id": "LSM-2048813", "requester_email": "a@b.example", "effective_date": "2026-12-20",
    "changes": [{"type": "replace_vehicle", "old_vin": "", "old_year": 2015, "old_make": "Ford", "old_model": "Focus",
                 "new_vin": VALID_VIN, "year": 2022, "make": "Honda", "model": "Accord"}],
    "confidence": {p: 0.95 for p in SWAP_PATHS},
    "missing": ["changes.0.old_vin"],
}


def swap_with(**old):
    return {**SWAP, "changes": [{**SWAP["changes"][0], **old}]}


def test_old_vehicle_by_year_make_model_is_not_missing():
    request = extract(C1, client=FakeClient(SWAP), spend=Spend(5))
    change = request.changes[0]
    assert (change.old_vin, change.old_year, change.old_make, change.old_model) == ("", 2015, "Ford", "Focus")
    assert request.missing == []
    assert needs_review(request) == []

    by_vin = {**swap_with(old_vin="1g1pgkbmxhy066308", old_year=0, old_make="", old_model=""),
              "missing": ["changes.0.old_year", "changes.0.old_make", "changes.0.old_model"]}
    request = extract(C1, client=FakeClient(by_vin), spend=Spend(5))
    assert request.changes[0].old_vin == "1G1PGKBMXHY066308"
    assert request.changes[0].old_year is None
    assert needs_review(request) == []

    request = extract(C1, client=FakeClient(swap_with(old_year=0)), spend=Spend(5))
    assert request.changes[0].old_year is None
    assert request.missing == ["changes.0.old_vin"]
    assert needs_review(request) == ["changes.0.old_vin"]


def test_implausible_old_year_lowers_confidence():
    for year in (1975, 2031):
        request = extract(C1, client=FakeClient(swap_with(old_year=year)), spend=Spend(5))
        assert request.changes[0].old_year == year
        assert request.confidence["changes.0.old_year"] <= 0.4
        assert needs_review(request) == ["changes.0.old_year"]
    request = extract(C1, client=FakeClient(swap_with(old_year=2027)), spend=Spend(5))
    assert request.confidence["changes.0.old_year"] == 0.95


def test_format_checks():
    data = {**ADDRESS, "policy_id": "12345", "changes": [
        {"type": "address", "street": "1 A St", "city": "Austin", "state": "Texas", "zip": "7862"}]}
    request = extract(C1, client=FakeClient(data), spend=Spend(5))
    assert request.confidence["policy_id"] <= 0.4
    assert request.confidence["changes.0.state"] <= 0.4
    assert request.confidence["changes.0.zip"] <= 0.4


def test_spend_cap_blocks_call():
    client = FakeClient(ADDRESS)
    with pytest.raises(SpendCapExceeded):
        extract(C1, client=client, spend=Spend(0.0001))
    assert client.calls == []


def test_spend_tracks_cost():
    spend = Spend(5)
    extract(C1, client=FakeClient(ADDRESS), spend=spend)
    assert spend.total == pytest.approx((1000 * 2 + 300 * 10) / 1e6)


def test_dry_run_makes_no_calls(monkeypatch):
    client = FakeClient(ADDRESS)
    request = extract(C1, client=client, dry_run=True)
    assert client.calls == []
    assert needs_review(request)
    monkeypatch.setenv("INTAKE_DRY_RUN", "1")
    extract(C1, client=client)
    assert client.calls == []


def test_intake_reads_only_email_and_attachments(monkeypatch, tmp_path):
    case = tmp_path / "C-0001"
    (case / "attachments").mkdir(parents=True)
    (case / "email.txt").write_text((C1 / "email.txt").read_text())
    (case / "meta.json").write_text('{"policy_id": "LSM-9999999"}')
    (case / "attachments" / "license.png").write_bytes(b"\x89PNG")
    read = []
    for name in ("read_text", "read_bytes"):
        original = getattr(Path, name)

        def spy(self, *a, _orig=original, **k):
            read.append(self)
            return _orig(self, *a, **k)

        monkeypatch.setattr(Path, name, spy)
    client = FakeClient(ADDRESS)
    extract(case, client=client, spend=Spend(5))
    assert {p.name for p in read} == {"email.txt", "license.png"}
    sent = json.dumps(client.calls[0]["messages"])
    assert "9999999" not in sent
    assert '"type": "image"' in sent


def test_score_intake_labels():
    kw = {"cases_dir": FIXTURES / "cases", "truth_dir": FIXTURES / "truth"}
    request = {
        "policy_id": "LSM-2048813",
        "effective_date": "2026-12-21",
        "changes": [{"type": "add_driver", "first": "Leo", "last": "Rivera", "dob": "",
                     "license_no": "5521", "license_state": "TX", "relation": "spouse"}],
        "confidence": {"changes.0.license_no": 0.4, "changes.0.relation": 0.95, "changes.0.first": 0.99},
        "missing": ["changes.0.dob"],
    }
    result = score_intake("C-9001", request, **kw)
    assert result["confident_error"] == 1
    assert result["errors"] == ["changes.0.relation: got 'spouse', want 'child'"]
    assert result["flagged"] == 2
    assert result["correct"] == 5
    assert (result["review_found"], result["review_expected"]) == (2, 2)


def test_score_intake_ignores_free_text_reason(tmp_path):
    (tmp_path / "cases" / "C-9002").mkdir(parents=True)
    (tmp_path / "truth").mkdir()
    (tmp_path / "cases" / "C-9002" / "meta.json").write_text(json.dumps({"policy_id": "LSM-2048813"}))
    (tmp_path / "truth" / "C-9002.json").write_text(json.dumps({
        "expected_effective_date": "2026-12-21",
        "expected_changes": [{"type": "remove_driver", "first": "Elliot", "last": "Whitcombe",
                              "reason": "moved out, has his own policy now"}],
        "expected_review_fields": [],
    }))
    request = {
        "policy_id": "LSM-2048813",
        "effective_date": "2026-12-21",
        "changes": [{"type": "remove_driver", "first": "Elliot", "last": "Whitcombe",
                     "reason": "Moved out and got his own insurance"}],
        "confidence": {"policy_id": 0.99, "effective_date": 0.99, "changes.0.first": 0.99,
                       "changes.0.last": 0.99, "changes.0.reason": 0.99},
        "missing": [],
    }
    result = score_intake("C-9002", request, cases_dir=tmp_path / "cases", truth_dir=tmp_path / "truth")
    assert (result["correct"], result["flagged"], result["confident_error"]) == (4, 0, 0)


def test_score_intake_c0001_perfect():
    request = extract(C1, client=FakeClient(ADDRESS), spend=Spend(5)).model_dump()
    result = score_intake("C-0001", request)
    assert (result["correct"], result["flagged"], result["confident_error"]) == (6, 0, 0)
    assert (result["needless_review"], result["sent_to_review"]) == (0, False)


def test_score_intake_counts_needless_review(tmp_path):
    (tmp_path / "cases" / "C-9003").mkdir(parents=True)
    (tmp_path / "truth").mkdir()
    (tmp_path / "cases" / "C-9003" / "meta.json").write_text(json.dumps({"policy_id": "LSM-2048813"}))
    (tmp_path / "truth" / "C-9003.json").write_text(json.dumps({
        "expected_effective_date": "2026-12-20",
        "expected_changes": [{"type": "replace_vehicle", "old_vin": "", "old_year": None, "old_make": "Ford",
                              "old_model": "Focus", "new_vin": VALID_VIN, "year": 2022, "make": "Honda",
                              "model": "Accord", "has_lienholder": False}],
        "expected_review_fields": [],
    }))
    kw = {"cases_dir": tmp_path / "cases", "truth_dir": tmp_path / "truth"}

    request = extract(C1, client=FakeClient(swap_with(old_year=0)), spend=Spend(5)).model_dump()
    result = score_intake("C-9003", request, **kw)
    assert (result["correct"], result["flagged"], result["confident_error"]) == (11, 0, 0)
    assert (result["needless_review"], result["sent_to_review"]) == (1, True)

    request["confidence"]["changes.0.make"] = 0.6
    result = score_intake("C-9003", request, **kw)
    assert (result["correct"], result["needless_review"]) == (11, 2)
