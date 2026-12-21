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
    assert review(request) == []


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


def test_the_emails_own_date_is_never_a_guess():
    data = {**ADDRESS, "effective_date": "2026-12-14", "confidence": {**ADDRESS["confidence"], "effective_date": 0.8}}
    request = extract(C1, client=FakeClient(data), spend=Spend(5))
    assert request.confidence["effective_date"] == 1.0
    assert "effective_date" not in review(request)

    other = {**data, "effective_date": "2026-12-20"}
    request = extract(C1, client=FakeClient(other), spend=Spend(5))
    assert request.confidence["effective_date"] == 0.8
    assert "effective_date" in review(request)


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
    assert review(request) == ["changes.0.new_vin"]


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


def docless(paths):
    return [p for p in paths if p != "documents.bill_of_sale"]


def review(request):
    return docless(needs_review(request))


def swap_with(**old):
    return {**SWAP, "changes": [{**SWAP["changes"][0], **old}]}


def test_old_vehicle_by_year_make_model_is_not_missing():
    request = extract(C1, client=FakeClient(SWAP), spend=Spend(5))
    change = request.changes[0]
    assert (change.old_vin, change.old_year, change.old_make, change.old_model) == ("", 2015, "Ford", "Focus")
    assert docless(request.missing) == []
    assert review(request) == []

    by_vin = {**swap_with(old_vin="1g1pgkbmxhy066308", old_year=0, old_make="", old_model=""),
              "missing": ["changes.0.old_year", "changes.0.old_make", "changes.0.old_model"]}
    request = extract(C1, client=FakeClient(by_vin), spend=Spend(5))
    assert request.changes[0].old_vin == "1G1PGKBMXHY066308"
    assert request.changes[0].old_year is None
    assert review(request) == []

    request = extract(C1, client=FakeClient(swap_with(old_year=0)), spend=Spend(5))
    assert request.changes[0].old_year is None
    assert docless(request.missing) == ["changes.0.old_vin"]
    assert review(request) == ["changes.0.old_vin"]


def test_implausible_old_year_lowers_confidence():
    for year in (1975, 2031):
        request = extract(C1, client=FakeClient(swap_with(old_year=year)), spend=Spend(5))
        assert request.changes[0].old_year == year
        assert request.confidence["changes.0.old_year"] <= 0.4
        assert review(request) == ["changes.0.old_year"]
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


@pytest.mark.parametrize("model, read, write", [("claude-sonnet-5-5", 0.10, 2.50), ("claude-opus-5-5", 0.20, 5.00),
                                                ("claude-haiku-5-5", 0.01, 0.125)])
def test_spend_prices_cache_reads_and_writes(model, read, write):
    spend = Spend(5)
    spend.add(model, SimpleNamespace(input_tokens=100, output_tokens=0, cache_read_input_tokens=10_000,
                                     cache_creation_input_tokens=2_000))
    plain = Spend(5)
    plain.add(model, SimpleNamespace(input_tokens=100, output_tokens=0))
    assert spend.total - plain.total == pytest.approx((10_000 * read + 2_000 * write) / 1e6)


def test_spend_treats_missing_or_null_cache_fields_as_zero():
    spend = Spend(5)
    spend.add("claude-sonnet-5-5", SimpleNamespace(input_tokens=1000, output_tokens=300,
                                                   cache_read_input_tokens=None, cache_creation_input_tokens=None))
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


def base(changes, **extra):
    return {
        "policy_id": "LSM-1219556", "requester_email": "a@b.example", "effective_date": "2026-12-12",
        "changes": changes,
        "confidence": {p: 0.95 for p in ("policy_id", "requester_email", "effective_date")},
        "missing": [], **extra,
    }


def make_case(tmp_path, attachments=()):
    case = tmp_path / "C-0099"
    (case / "attachments").mkdir(parents=True)
    (case / "email.txt").write_text("From: a@b.example\nDate: 2026-12-14 09:00\n\nplease update")
    for name in attachments:
        (case / "attachments" / name).write_bytes(b"\x89PNG")
    return case


def run(case, data):
    return extract(case, client=FakeClient(data), spend=Spend(5))


def test_tool_schema_and_prompt_cover_new_types():
    from intake.extract import SYSTEM, tool_schema

    props = tool_schema()["input_schema"]["properties"]
    change = props["changes"]["items"]["properties"]
    assert {"mailing_address", "name_correction"} <= set(change["type"]["enum"])
    assert {"suffix", "driver_first", "new_last", "new_suffix"} <= set(change)
    assert "approval_code" in props
    assert "UW-" in SYSTEM and "C-00" not in SYSTEM
    assert "that mapping is certain" in SYSTEM


def test_add_driver_name_in_correction_fields_is_recovered():
    from intake.extract import SYSTEM, tool_schema

    driver = {"type": "add_driver", "driver_first": "Avery", "driver_last": "Quill", "dob": "1950-02-03",
              "license_no": "11223344", "license_state": "TX", "relation": "other"}
    data = base([driver])
    data["confidence"].update({"changes.0.driver_first": 0.97, "changes.0.driver_last": 0.96})
    sent = {**data["confidence"]}
    request = run(C1, data)
    assert (request.changes[0].first, request.changes[0].last) == ("Avery", "Quill")
    assert "changes.0.first" not in request.missing and "changes.0.last" not in request.missing
    assert request.confidence["changes.0.first"] == 0.97
    assert data["confidence"] == sent
    removal = run(C1, base([{"type": "remove_driver", "driver_first": "Jordan", "driver_last": "Pell"}]))
    assert (removal.changes[0].first, removal.changes[0].last) == ("Jordan", "Pell")
    change = tool_schema()["input_schema"]["properties"]["changes"]["items"]["properties"]
    assert "name_correction only" in change["driver_first"]["description"]
    assert "add_driver and remove_driver put the driver's name in first and last" in SYSTEM
    assert "don't guess about it" in SYSTEM


def test_add_driver_suffix_normalised():
    driver = {"type": "add_driver", "first": "Raymond", "last": "Ortiz", "suffix": "sr", "dob": "1958-04-22",
              "license_no": "123", "license_state": "tx", "relation": "other"}
    request = run(C1, base([driver]))
    assert request.changes[0].suffix == "Sr."
    assert request.confidence["changes.0.suffix"] == 0.5
    odd = run(C1, base([{**driver, "suffix": "Esq"}]))
    assert odd.changes[0].suffix == "Esq"
    assert odd.confidence["changes.0.suffix"] <= 0.4


def test_mailing_change_checks_state_and_zip():
    mail = {"type": "mailing_address", "street": "612 Tanglewood Dr", "city": "Buda", "state": "tx", "zip": "78610"}
    request = run(C1, base([mail]))
    assert request.changes[0].type == "mailing_address" and request.changes[0].state == "TX"
    assert request.documents == {} and request.missing == []
    bad = run(C1, base([{**mail, "state": "Texas", "zip": "786"}]))
    assert bad.confidence["changes.0.state"] <= 0.4 and bad.confidence["changes.0.zip"] <= 0.4


def test_name_correction():
    fix = {"type": "name_correction", "driver_first": "Landon", "driver_last": "Flanagan",
           "new_first": "Landon", "new_last": "Flanagan", "new_suffix": "jr"}
    request = run(C1, base([fix]))
    assert request.changes[0].new_suffix == "Jr."
    gone = run(C1, base([{**fix, "new_last": ""}]))
    assert "changes.0.new_last" in gone.missing


def test_backdated_case_with_code_and_bad_code():
    change = {"type": "address", "street": "5021 Ocean Dr", "city": "Corpus Christi", "state": "TX", "zip": "78412"}
    request = run(C1, base([change], approval_code="uw-48213", confidence={"approval_code": 0.97}))
    assert request.approval_code == "UW-48213"
    assert request.confidence["approval_code"] == 0.97

    bad = run(C1, base([change], approval_code="UW-4821", notes="backdated"))
    assert bad.approval_code == ""
    assert "UW-4821" in bad.notes and bad.notes.startswith("backdated")
    assert "approval_code" in needs_review(bad)

    none = run(C1, base([change]))
    assert none.approval_code == "" and none.confidence["approval_code"] == 1.0


NEW_SWAP = {"type": "replace_vehicle", "old_vin": "", "old_year": 2019, "old_make": "Dodge", "old_model": "Charger",
        "new_vin": VALID_VIN, "year": 2027, "make": "Porsche", "model": "Cayenne", "has_lienholder": False}


def test_replace_vehicle_with_bill_of_sale(tmp_path):
    case = make_case(tmp_path, ["bill_of_sale_porsche.png", "other.png"])
    request = run(case, base([NEW_SWAP]))
    assert Path(request.documents["bill_of_sale"]).name == "bill_of_sale_porsche.png"
    assert "documents.bill_of_sale" not in request.missing

    named = make_case(tmp_path / "x", ["scan1.png"])
    request = run(named, base([NEW_SWAP], bill_of_sale_attachment="scan1.png"))
    assert Path(request.documents["bill_of_sale"]).name == "scan1.png"


def test_replace_vehicle_without_bill_of_sale(tmp_path):
    request = run(make_case(tmp_path), base([NEW_SWAP], missing=["documents.bill_of_sale"]))
    assert request.documents == {}
    assert request.missing == ["documents.bill_of_sale"]
    assert "documents.bill_of_sale" in needs_review(request)


def test_real_case_documents_path_is_repo_relative():
    case = ROOT / "data" / "cases" / "C-0049"
    request = run(case, base([NEW_SWAP]))
    assert request.documents["bill_of_sale"] == "data/cases/C-0049/attachments/bill_of_sale_porsche.png"
    request = run(ROOT / "data" / "cases" / "C-0053", base([NEW_SWAP]))
    assert request.missing == ["documents.bill_of_sale"]


def test_intake_never_opens_meta_or_truth_for_new_case(monkeypatch, tmp_path):
    case = make_case(tmp_path, ["bill_of_sale.png"])
    (case / "meta.json").write_text("{}")
    opened = []
    original = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: (opened.append(self), original(self, *a, **k))[1])
    monkeypatch.setattr(Path, "read_bytes", lambda self, *a, **k: (opened.append(self), b"x")[1])
    run(case, base([NEW_SWAP]))
    assert {p.name for p in opened} == {"email.txt", "bill_of_sale.png"}


def test_score_intake_new_truth_shapes():
    name = {"type": "name_correction", "driver_first": "Landon", "driver_last": "Flanagan",
            "new_first": "Landon", "new_last": "Flanagan", "new_suffix": "Jr."}
    request = run(C1, base([name], policy_id="LSM-4098182", effective_date="2026-12-03")).model_dump()
    result = score_intake("C-0045", request)
    assert result["confident_error"] == 0 and result["errors"] == []
    assert result["correct"] == 7

    swap = {**NEW_SWAP, "old_make": "Hyundai", "old_model": "Elantra", "new_vin": "JM3KFBDM7M0412879",
            "year": 2021, "make": "Mazda", "model": "CX-5"}
    request = run(ROOT / "data" / "cases" / "C-0053", base([swap], policy_id="LSM-8910388",
                                                         effective_date="2026-12-15")).model_dump()
    result = score_intake("C-0053", request)
    assert result["confident_error"] == 0
    assert (result["review_found"], result["review_expected"]) == (1, 1)
