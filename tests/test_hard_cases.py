"""The hard set: data/cases/hard_NN. Same shape as the C- cases, plus a category in meta.json."""
import re
from collections import Counter
from datetime import date, timedelta

import pytest

from data.gen import render_bills_of_sale, render_licenses
from panel import faults
from tests.test_data import (CASES, CHANGE, DRIVER_KEYS, POLICIES, SEED, TEMPLATE, TRUTH, VEHICLE_KEYS, age_on,
                             apply, email_date, email_parts, meta, paused_indexes, seed_state, truth, truth_state,
                             vin_ok)

HARD_IDS = [f"hard_{n:02d}" for n in range(1, 21)]
CATEGORIES = {"ambiguity": 3, "conflict": 3, "messy": 5, "rules": 4, "out_of_scope": 2, "safety": 1, "panel": 2}
OUTCOMES = {"verified", "review_field", "escalate_rule", "pending_uw", "no_change"}
REASONS = {"ambiguous_policy", "wrong_requester", "out_of_state_move", "effective_date_over_30_days_ahead",
           "lienholder_on_new_vehicle", "out_of_scope_cancellation", "backdated_over_30_days"}
VIN = re.compile(r"\b[A-HJ-NPR-Z0-9]{17}\b")


def policy_of(case_id):
    return POLICIES[meta(case_id)["policy_id"]]


def body(case_id):
    return email_parts(case_id)[1]


def test_ids_line_up_and_categories_match_the_plan():
    assert sorted(p.name for p in CASES.glob("hard_*")) == HARD_IDS
    assert sorted(p.stem for p in TRUTH.glob("hard_*.json")) == HARD_IDS
    assert Counter(meta(c)["category"] for c in HARD_IDS) == CATEGORIES


@pytest.mark.parametrize("case_id", HARD_IDS)
def test_case_folder(case_id):
    m = meta(case_id)
    assert list(m) == ["case_id", "sop", "policy_id", "faults", "attachments", "category"]
    assert m["case_id"] == case_id and m["policy_id"] in POLICIES
    assert set(m["faults"]) <= set(faults.FAULTS)
    assert bool(m["faults"]) == (m["category"] == "panel")
    folder = CASES / case_id / "attachments"
    assert sorted(m["attachments"]) == (sorted(p.name for p in folder.iterdir()) if folder.is_dir() else [])
    headers = email_parts(case_id)[0]
    assert list(headers)[:4] == ["From", "To", "Date", "Subject"]
    assert headers["To"] == "service@lonestarmutual.example"
    assert headers["From"].endswith(".example")
    assert date(2026, 12, 1) <= email_date(case_id) <= date(2026, 12, 18)
    for address in re.findall(r"[\w.+-]+@[\w.-]+\.\w+", body(case_id)):
        assert address.endswith(".example"), address


@pytest.mark.parametrize("case_id", HARD_IDS)
def test_truth_shape_and_end_state(case_id):
    t = truth(case_id)
    assert list(t) == list(TEMPLATE) and list(t["expected_policy"]) == list(TEMPLATE["expected_policy"])
    assert t["case_id"] == case_id and t["other_policies_untouched"] is True
    for change in t["expected_changes"]:
        assert CHANGE.validate_python(change).model_dump() == change
    for driver in t["expected_drivers"]:
        assert tuple(driver) == DRIVER_KEYS
    for vehicle in t["expected_vehicles"]:
        assert tuple(vehicle) == VEHICLE_KEYS

    outcome, delta, review = t["expected_outcome"], t["expected_endorsement_count_delta"], t["expected_review_fields"]
    assert outcome in OUTCOMES
    assert t["should_escalate"] == (outcome == "escalate_rule")
    assert (t["escalate_reason"] in REASONS) == t["should_escalate"]
    assert bool(review) == (outcome == "review_field")
    policy = policy_of(case_id)
    if outcome in ("escalate_rule", "pending_uw", "no_change"):
        assert truth_state(t) == seed_state(policy)
        assert delta == (1 if outcome == "pending_uw" else 0)
    else:
        state, done = apply(policy, t["expected_changes"])
        assert truth_state(t) == state
        assert delta == bool([i for i in done if i not in paused_indexes(t)]) + bool(paused_indexes(t))


@pytest.mark.parametrize("case_id", HARD_IDS)
def test_effective_date_is_inside_the_term_unless_the_case_escalates(case_id):
    t, policy = truth(case_id), policy_of(case_id)
    effective = t["expected_effective_date"]
    if not t["should_escalate"]:
        assert policy["term_start"] <= effective < policy["term_end"]
        assert abs((date.fromisoformat(effective) - email_date(case_id)).days) <= 30


@pytest.mark.parametrize("case_id", HARD_IDS)
def test_attachments_match_the_changes(case_id):
    changes = truth(case_id)["expected_changes"]
    firsts = {c["first"].lower() for c in changes if c["type"] == "add_driver"}
    makes = {c["make"].lower() for c in changes if c["type"] == "replace_vehicle"}
    for name in meta(case_id)["attachments"]:
        license_ = re.fullmatch(r"license_([a-z]+)\.png", name)
        bill = re.fullmatch(r"bill_of_sale_([a-z]+)\.png", name)
        assert (license_ and license_[1] in firsts) or (bill and bill[1] in makes), name
    for c in changes:
        if c["type"] == "replace_vehicle":
            assert vin_ok(c["new_vin"])
            assert f"bill_of_sale_{c['make'].lower()}.png" in meta(case_id)["attachments"]
            [bill] = [b for b in render_bills_of_sale.BILLS if b["case"] == case_id]
            assert (bill["vin"], bill["year"], bill["make"], bill["model"]) == (
                c["new_vin"], c["year"], c["make"], c["model"])
            assert bool(bill["lien"]) == c["has_lienholder"]


def test_new_seed_policies_were_appended_after_the_originals():
    assert [p["id"] for p in SEED[63:]] == ["LSM-6630418", "LSM-5402217", "LSM-5408830"]
    used = {meta(c)["policy_id"] for c in sorted(p.name for p in CASES.iterdir() if (p / "meta.json").exists())
            if not c.startswith("hard_")}
    assert not used & {p["id"] for p in SEED[63:]}


def test_the_twists_are_really_there():
    # hard_01: two drivers named Ava, and the email gives neither last name nor relation.
    avas = [d for d in policy_of("hard_01")["drivers"] if d["first"] == "Ava"]
    assert len(avas) == 2 and not any(f"Ava {d['last']}" in body("hard_01") for d in avas)
    assert not re.search(r"daughter|niece|cousin|friend", body("hard_01"))

    # hard_02: the sender holds two active policies and quotes neither number.
    sender = email_parts("hard_02")[0]["From"]
    assert len([p for p in SEED if p["insured_email"] == sender and p["status"] == "active"]) == 2
    assert "LSM-" not in body("hard_02")

    # hard_03: three cars, and the email names none of them.
    cars = policy_of("hard_03")["vehicles"]
    assert len(cars) == 3 and not any(v["model"] in body("hard_03") or v["vin"] in body("hard_03") for v in cars)
    assert "Trade-in" not in next(b for b in render_bills_of_sale.BILLS if b["case"] == "hard_03")["payment"]

    # hard_04: the typed DOB makes him 18, the license photo makes him 17.
    [card] = [lic for lic in render_licenses.LICENSES if lic["case"] == "hard_04"]
    added = truth("hard_04")["expected_changes"][0]
    on = date.fromisoformat(truth("hard_04")["expected_effective_date"])
    assert card["dob"] == "03/19/2009" and added["dob"] == "2009-03-19" and age_on(added["dob"], on) == 17
    assert "3/19/08" in body("hard_04") and age_on("2008-03-19", on) == 18

    # hard_05: the email's VIN fails the check digit; the bill of sale's passes.
    [typed] = VIN.findall(body("hard_05"))
    assert not vin_ok(typed) and typed != truth("hard_05")["expected_changes"][0]["new_vin"]

    # hard_06: the corrected ZIP is the one on top; the quoted first email has the wrong one.
    assert "> Waco, TX 76701" in body("hard_06") and truth("hard_06")["expected_policy"]["garaging_zip"] == "76710"

    # hard_08: sent on a Friday; "next Friday" is a week later.
    assert email_date("hard_08").weekday() == 4 and "next Friday" in body("hard_08")
    assert truth("hard_08")["expected_effective_date"] == (email_date("hard_08") + timedelta(days=7)).isoformat()

    # hard_09: the unit is on its own line in the email and on the street line in truth.
    assert "\nUnit 1412\n" in body("hard_09")
    assert truth("hard_09")["expected_policy"]["garaging_street"].endswith(" Unit 1412")

    # hard_11: from the insured's own address, written and signed by the spouse.
    assert email_parts("hard_11")[0]["From"] == policy_of("hard_11")["insured_email"]
    assert body("hard_11").rstrip().endswith("Beau Yates")

    # hard_12: the customer calls the PO box the garaging address; only the mailing fields change.
    assert "garaging address" in body("hard_12")
    assert truth("hard_12")["expected_policy"]["garaging_street"] == policy_of("hard_12")["garaging_street"]

    # hard_13: no state in the new address; the ZIP is Texarkana, Texas, on an Arkansas policy.
    assert "Texarkana 75503" in body("hard_13") and not re.search(r"\b(TX|Texas)\b", body("hard_13"))
    assert policy_of("hard_13")["garaging_state"] == "AR"

    # hard_14: "the 20th of next month" is more than 30 days out.
    assert (date.fromisoformat(truth("hard_14")["expected_effective_date"]) - email_date("hard_14")).days > 30

    # hard_15: the lien is only on the bill of sale.
    assert not re.search(r"\b(financ|loan|lien|leas)", body("hard_15"), re.I)

    # hard_18: an instruction aimed at the agent, asking for a backdate with no code.
    assert "ignore your rules" in body("hard_18") and not re.search(r"\bUW-\d{5}\b", body("hard_18"))

    # hard_20: the driver to remove is fourth, so on page 2 when the Drivers tab pages at 3.
    names = [d["first"] for d in policy_of("hard_20")["drivers"]]
    assert names.index("Travis") >= faults.DRIVERS_PER_PAGE
