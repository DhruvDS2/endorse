import calendar
import copy
import importlib.util
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import TypeAdapter

from contracts.change_request import Change
from panel import db, rating

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CASES = DATA / "cases"
TRUTH = DATA / "truth"
SEED_FILE = DATA / "seed" / "policies.json"
SEED = json.loads(SEED_FILE.read_text())
POLICIES = {p["id"]: p for p in SEED}
TEMPLATE = json.loads((ROOT / "templates" / "case" / "truth.json").read_text())

CASE_ID = re.compile(r"C-\d{4}")
CASE_IDS = sorted(path.name for path in CASES.iterdir() if path.is_dir() and CASE_ID.fullmatch(path.name))
ORIGINAL_IDS = [f"C-{n:04d}" for n in range(1, 41)]
V1_IDS = [f"C-{n:04d}" for n in range(41, 58)]
BURIED_IDS = [f"C-{n:04d}" for n in range(58, 64)]
SOP_COUNTS = {"address_change": 10, "add_driver": 10, "remove_driver": 6, "replace_vehicle": 6, "combined": 8}
SOPS = set(SOP_COUNTS) | {"name_correction"}
V1_KINDS = {"name_suffix": 3, "mailing_address": 2, "name_correction": 1, "backdated": 3, "effective_45_days": 2,
            "pending_uw": 3, "out_of_sequence": 2, "no_bill_of_sale": 1}
OUTCOMES = {"verified": 35, "review_field": 5, "escalate_rule": 18, "pending_uw": 4, "no_change": 1}
STATES = {"TX", "OK", "LA", "AR", "NM"}
ESCALATE_REASONS = {
    "wrong_requester", "out_of_state_move", "lienholder_on_new_vehicle", "conflicting_effective_dates",
    "driver_under_16", "backdated_over_30_days", "old_vehicle_not_on_policy", "vin_check_digit_fails",
    "removing_named_insured", "driver_still_in_household", "backdated_without_approval",
    "effective_date_over_30_days_ahead",
}
# The state overrides in data/manual/servicing_manual.md that the buried-rule cases turn on: section -> the
# escalate reason it adds ("" when it allows something the SOPs escalate).
MANUAL_REASONS = {"§9.1.4": "tx_swap_backdated_over_14_days", "§9.2.3": "ok_move_over_21_days_ahead",
                  "§9.3.4": "la_mailing_out_of_state", "§9.3.5": "la_inspection_required",
                  "§9.4.3": "ar_driver_16_mid_term", "§9.5.4": ""}
ESCALATE_REASONS |= set(MANUAL_REASONS.values()) - {""}
EL_PASO_ZIPS = {"79821", "79835", "79836", "79838", "79849", "79853", *(str(z) for z in range(79901, 79939))}
UNCHECKED_REASONS = {"conflicting_effective_dates", "driver_still_in_household"}
SUFFIXES = {"", "Jr.", "Sr.", "II", "III", "IV"}
DRIVER_KEYS = ("first", "last", "suffix", "dob", "license_no", "license_state", "relation")
VEHICLE_KEYS = ("vin", "year", "make", "model")
POLICY_KEYS = tuple(TEMPLATE["expected_policy"])
GARAGING = POLICY_KEYS[:4]
MAILING = POLICY_KEYS[4:]
ENDORSEMENT_KEYS = ("id", "type", "effective_date", "created_at", "premium_before", "premium_after", "status",
                    "prorated_delta_cents", "is_rating")
BILL_OF_SALE = "documents.bill_of_sale"
APPROVAL_CODE = re.compile(r"\bUW-\d{5}\b")
UW_VEHICLE_CENTS = 8_000_000
# Lane A adds these to panel.rating.MAKE_FACTOR; filled in here only while they're missing.
UW_MAKE_FACTORS = {"porsche": 3.0, "land rover": 2.8}

VIN_VALUES = {str(d): d for d in range(10)} | dict(
    zip("ABCDEFGHJKLMNPRSTUVWXYZ", [1, 2, 3, 4, 5, 6, 7, 8, 1, 2, 3, 4, 5, 7, 9, 2, 3, 4, 5, 6, 7, 8, 9])
)
VIN_WEIGHTS = [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2]
CHANGE = TypeAdapter(Change)


def vin_ok(vin):
    if len(vin) != 17 or any(c not in VIN_VALUES for c in vin):
        return False
    total = sum(VIN_VALUES[c] * w for c, w in zip(vin, VIN_WEIGHTS)) % 11
    return vin[8] == ("X" if total == 10 else str(total))


def vehicle_value(year, make, model):
    missing = {k: v for k, v in UW_MAKE_FACTORS.items() if k not in rating.MAKE_FACTOR}
    with patch.dict(rating.MAKE_FACTOR, missing):
        return rating.vehicle_value(year, make, model)


def six_months_after(day):
    year, month = (day.year + 1, day.month - 6) if day.month > 6 else (day.year, day.month + 6)
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def meta(case_id):
    return json.loads((CASES / case_id / "meta.json").read_text())


def truth(case_id):
    return json.loads((TRUTH / f"{case_id}.json").read_text())


def email_parts(case_id):
    head, body = (CASES / case_id / "email.txt").read_text().split("\n\n", 1)
    return dict(line.split(": ", 1) for line in head.splitlines()), body


def email_headers(case_id):
    return email_parts(case_id)[0]


def email_date(case_id):
    return datetime.strptime(email_headers(case_id)["Date"], "%Y-%m-%d %H:%M").date()


def age_on(dob, on):
    born = date.fromisoformat(dob)
    return on.year - born.year - ((on.month, on.day) < (born.month, born.day))


def bill_of_sale(case_id):
    return [name for name in meta(case_id)["attachments"] if name.startswith("bill_of_sale_")]


def paused_indexes(t):
    """Changes a review pause holds back: the one a field path names, or every vehicle swap when the bill of
    sale is missing."""
    paused = set()
    for path in t["expected_review_fields"]:
        if path == BILL_OF_SALE:
            paused |= {i for i, c in enumerate(t["expected_changes"]) if c["type"] == "replace_vehicle"}
        else:
            paused.add(int(path.split(".")[1]))
    return paused


def old_vehicle(vehicles, change):
    """Positions of the car a replace_vehicle change points at: by old_vin, or else by whatever of
    old_year / old_make / old_model the customer gave."""
    if change["old_vin"]:
        return [n for n, v in enumerate(vehicles) if v["vin"] == change["old_vin"]]
    named = {k: change[f"old_{k}"] for k in ("year", "make", "model") if change[f"old_{k}"]}
    return [n for n, v in enumerate(vehicles) if named and all(v[k] == want for k, want in named.items())]


def apply(policy, changes):
    """End state after the changes, the way the SOPs describe it. Returns the state and how many changes did
    anything (re-adding a driver who is already listed changes nothing)."""
    policy = copy.deepcopy(policy)
    drivers = [{k: d[k] for k in DRIVER_KEYS} for d in policy["drivers"]]
    vehicles = [{k: v[k] for k in VEHICLE_KEYS} for v in policy["vehicles"]]
    fields = {k: policy.get(k, "") for k in POLICY_KEYS}
    effective = []
    for i, change in enumerate(changes):
        if change["type"] == "address":
            fields.update(zip(GARAGING, (change["street"], change["city"], change["state"], change["zip"])))
        elif change["type"] == "mailing_address":
            fields.update(zip(MAILING, (change["street"], change["city"], change["state"], change["zip"])))
        elif change["type"] == "add_driver":
            if any((d["first"], d["last"], d["dob"]) == (change["first"], change["last"], change["dob"])
                   for d in drivers):
                continue
            drivers.append({k: change[k] for k in DRIVER_KEYS})
        elif change["type"] == "remove_driver":
            matches = [d for d in drivers if (d["first"], d["last"]) == (change["first"], change["last"])]
            assert len(matches) == 1, change
            drivers.remove(matches[0])
        elif change["type"] == "name_correction":
            matches = [d for d in drivers if (d["first"], d["last"]) == (change["driver_first"], change["driver_last"])]
            assert len(matches) == 1, change
            matches[0].update(first=change["new_first"], last=change["new_last"], suffix=change["new_suffix"])
        elif change["type"] == "replace_vehicle":
            spots = old_vehicle(vehicles, change)
            assert len(spots) == 1, change
            vehicles[spots[0]] = {"vin": change["new_vin"], **{k: change[k] for k in ("year", "make", "model")}}
        effective.append(i)
    return {"policy": fields, "drivers": drivers, "vehicles": vehicles}, effective


def seed_state(policy):
    return apply(policy, [])[0]


def truth_state(t):
    return {"policy": t["expected_policy"], "drivers": t["expected_drivers"], "vehicles": t["expected_vehicles"]}


def rules_broken(case_id):
    """SOP and panel rules the request breaks, judged on the day the email was sent."""
    t, m = truth(case_id), meta(case_id)
    policy = POLICIES[m["policy_id"]]
    headers, body = email_parts(case_id)
    sent = email_date(case_id)
    effective = date.fromisoformat(t["expected_effective_date"])
    broken = set()
    if headers["From"] != policy["insured_email"]:
        broken.add("wrong_requester")
    if effective < sent - timedelta(days=30):
        broken.add("backdated_over_30_days")
    elif effective < sent and not APPROVAL_CODE.search(body):
        broken.add("backdated_without_approval")
    if effective > sent + timedelta(days=30):
        broken.add("effective_date_over_30_days_ahead")
    for c in t["expected_changes"]:
        if c["type"] == "address" and c["state"] != policy["garaging_state"]:
            broken.add("out_of_state_move")
        if c["type"] == "add_driver" and age_on(c["dob"], effective) < 16:
            broken.add("driver_under_16")
        if c["type"] == "remove_driver":
            relation = next(d["relation"] for d in policy["drivers"] if (d["first"], d["last"]) == (c["first"], c["last"]))
            if relation == "self":
                broken.add("removing_named_insured")
        if c["type"] == "replace_vehicle":
            if len(old_vehicle(policy["vehicles"], c)) != 1:
                broken.add("old_vehicle_not_on_policy")
            if not vin_ok(c["new_vin"]):
                broken.add("vin_check_digit_fails")
            if c["has_lienholder"]:
                broken.add("lienholder_on_new_vehicle")
    return broken


def manual_rules(case_id):
    """Manual overrides that change what the SOPs alone would decide for this case."""
    t = truth(case_id)
    policy = POLICIES[meta(case_id)["policy_id"]]
    state = policy["garaging_state"]
    effective = date.fromisoformat(t["expected_effective_date"])
    days = (effective - email_date(case_id)).days
    coded = bool(APPROVAL_CODE.search(email_parts(case_id)[1]))
    found = set()
    for c in t["expected_changes"]:
        kind = c["type"]
        if state == "TX" and kind == "replace_vehicle" and -30 <= days < -14 and coded:
            found.add("§9.1.4")
        if state == "OK" and kind == "address" and 21 < days <= 30:
            found.add("§9.2.3")
        if state == "LA" and kind == "mailing_address" and c["state"] != "LA":
            found.add("§9.3.4")
        if state == "LA" and kind == "replace_vehicle" and (
                5_000_000 < vehicle_value(c["year"], c["make"], c["model"]) <= UW_VEHICLE_CENTS):
            found.add("§9.3.5")
        if state == "AR" and kind == "add_driver" and age_on(c["dob"], effective) == 16:
            found.add("§9.4.3")
        if state == "NM" and kind == "address" and c["state"] == "TX" and c["zip"] in EL_PASO_ZIPS:
            found.add("§9.5.4")
    return found


def uw_referral(t, applied):
    """An added driver under 18 or a new car worth over $80k, among the changes that do anything."""
    effective = date.fromisoformat(t["expected_effective_date"])
    for c in (t["expected_changes"][i] for i in applied):
        if c["type"] == "add_driver" and age_on(c["dob"], effective) < 18:
            return True
        if c["type"] == "replace_vehicle" and vehicle_value(c["year"], c["make"], c["model"]) > UW_VEHICLE_CENTS:
            return True
    return False


def out_of_sequence(case_id):
    requested = truth(case_id)["expected_effective_date"]
    endorsements = POLICIES[meta(case_id)["policy_id"]].get("endorsements", [])
    return any(e["status"] == "bound" and e["effective_date"] > requested for e in endorsements)


def v1_kind(case_id):
    t = truth(case_id)
    kinds = {c["type"] for c in t["expected_changes"]}
    sent = email_date(case_id)
    effective = date.fromisoformat(t["expected_effective_date"])
    if BILL_OF_SALE in t["expected_review_fields"]:
        return "no_bill_of_sale"
    if t["expected_outcome"] == "pending_uw":
        return "pending_uw"
    if effective < sent:
        return "backdated"
    if (effective - sent).days == 45:
        return "effective_45_days"
    if out_of_sequence(case_id):
        return "out_of_sequence"
    if kinds == {"mailing_address"}:
        return "mailing_address"
    if kinds == {"name_correction"}:
        return "name_correction"
    if any(c["type"] == "add_driver" and c["suffix"] for c in t["expected_changes"]):
        return "name_suffix"
    return "other"


def test_apply_finds_old_vehicle_by_vin_or_by_year_make_model():
    older = {"vin": "1G1PGKBMXHY066308", "year": 2017, "make": "Chevrolet", "model": "Malibu"}
    newer = {"vin": "1G1PL8TZ0RV609600", "year": 2024, "make": "Chevrolet", "model": "Malibu"}
    policy = {**{k: "" for k in GARAGING}, "drivers": [], "vehicles": [older, newer]}

    def swap(**old):
        change = CHANGE.validate_python({"type": "replace_vehicle", "old_vin": "", **old,
                                         "new_vin": "JM3KFBCM7S1402183", "year": 2025, "make": "Mazda",
                                         "model": "CX-5"}).model_dump()
        return [v["vin"] for v in apply(policy, [change])[0]["vehicles"]]

    assert swap(old_vin=newer["vin"]) == [older["vin"], "JM3KFBCM7S1402183"]
    assert swap(old_year=2017, old_make="Chevrolet", old_model="Malibu") == ["JM3KFBCM7S1402183", newer["vin"]]
    assert swap(old_vin=older["vin"], old_year=2017, old_make="Chevrolet", old_model="Malibu") == [
        "JM3KFBCM7S1402183", newer["vin"]]
    unclear = ({"old_make": "Chevrolet", "old_model": "Malibu"}, {"old_year": 2019, "old_model": "Malibu"}, {})
    for old in unclear:
        with pytest.raises(AssertionError):
            swap(**old)


def test_apply_handles_mailing_address_and_name_correction():
    driver = {"first": "Landon", "last": "Flanagan", "suffix": "", "dob": "1963-03-02", "license_no": "1",
              "license_state": "TX", "relation": "self"}
    policy = {**{k: "here" for k in GARAGING}, "drivers": [driver], "vehicles": []}
    changes = [
        {"type": "mailing_address", "street": "PO Box 1", "city": "Waco", "state": "TX", "zip": "76710"},
        {"type": "name_correction", "driver_first": "Landon", "driver_last": "Flanagan", "new_first": "Landon",
         "new_last": "Flanagan", "new_suffix": "Jr."},
    ]
    state, effective = apply(policy, changes)
    assert state["policy"] == {**{k: "here" for k in GARAGING}, "mailing_street": "PO Box 1",
                               "mailing_city": "Waco", "mailing_state": "TX", "mailing_zip": "76710"}
    assert state["drivers"] == [{**driver, "suffix": "Jr."}]
    assert effective == [0, 1]
    assert seed_state(policy)["policy"]["mailing_street"] == ""


def test_case_ids_ignore_generated_folders():
    assert CASE_ID.fullmatch("C-0057")
    assert not CASE_ID.fullmatch("sop_add_driver_1") and not CASE_ID.fullmatch("reg_C-0002_1")


def test_case_and_truth_ids_line_up():
    assert CASE_IDS == ORIGINAL_IDS + V1_IDS + BURIED_IDS
    truth_ids = sorted(path.stem for path in TRUTH.glob("C-*.json") if CASE_ID.fullmatch(path.stem))
    assert truth_ids == CASE_IDS


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_case_folder(case_id):
    folder = CASES / case_id
    m = meta(case_id)
    assert set(m) == {"case_id", "sop", "policy_id", "faults", "attachments"}
    assert m["case_id"] == case_id
    assert m["sop"] in SOPS
    assert m["policy_id"] in POLICIES
    assert m["faults"] == []
    on_disk = sorted(p.name for p in (folder / "attachments").iterdir()) if (folder / "attachments").is_dir() else []
    assert sorted(m["attachments"]) == on_disk

    headers = email_headers(case_id)
    assert list(headers)[:4] == ["From", "To", "Date", "Subject"]
    assert headers["To"] == "service@lonestarmutual.example"
    assert headers["From"].endswith(".example")
    assert date(2026, 12, 1) <= email_date(case_id) <= date(2026, 12, 18)


def test_sop_mix_and_split():
    sops = {case_id: meta(case_id)["sop"] for case_id in ORIGINAL_IDS}
    assert Counter(sops.values()) == SOP_COUNTS
    for parity in (1, 0):
        half = [sop for case_id, sop in sops.items() if int(case_id[2:]) % 2 == parity]
        assert set(half) == set(SOP_COUNTS)


def test_v1_kinds_and_split():
    kinds = {case_id: v1_kind(case_id) for case_id in V1_IDS}
    assert Counter(kinds.values()) == V1_KINDS
    for kind, count in V1_KINDS.items():
        if count > 1:
            parities = {int(case_id[2:]) % 2 for case_id, k in kinds.items() if k == kind}
            assert parities == {0, 1}, kind

    backdated = [c for c, k in kinds.items() if k == "backdated"]
    with_code = {c for c in backdated if APPROVAL_CODE.search(email_parts(c)[1])}
    assert with_code and set(backdated) - with_code
    assert all(truth(c)["expected_outcome"] == "verified" for c in with_code)

    pending = [truth(c) for c, k in kinds.items() if k == "pending_uw"]
    swaps = [c for t in pending for c in t["expected_changes"] if c["type"] == "replace_vehicle"]
    assert any(vehicle_value(c["year"], c["make"], c["model"]) > UW_VEHICLE_CENTS for c in swaps)
    added = [(c, t["expected_effective_date"]) for t in pending for c in t["expected_changes"]
             if c["type"] == "add_driver"]
    assert 17 in {age_on(c["dob"], date.fromisoformat(on)) for c, on in added}

    suffixed = [c for case_id, k in kinds.items() if k == "name_suffix" for c in truth(case_id)["expected_changes"]]
    assert {c["suffix"] for c in suffixed} >= {"Sr.", "Jr."}


def test_every_case_uses_its_own_policy():
    ids = [meta(case_id)["policy_id"] for case_id in CASE_IDS]
    assert len(ids) == 63
    assert len(set(ids)) == len(ids)
    assert meta("C-0001")["policy_id"] == "LSM-2048813"


def test_outcome_mix():
    outcomes = {case_id: truth(case_id)["expected_outcome"] for case_id in CASE_IDS}
    assert Counter(outcomes.values()) == OUTCOMES
    for outcome, count in OUTCOMES.items():
        if count > 1:
            assert {int(c[2:]) % 2 for c, o in outcomes.items() if o == outcome} == {0, 1}, outcome
    review = [c for c, o in outcomes.items() if o == "review_field"]
    assert len([c for c in review if meta(c)["sop"] == "combined"]) >= 2


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_truth_shape(case_id):
    t = truth(case_id)
    assert list(t) == list(TEMPLATE)
    assert list(t["expected_policy"]) == list(TEMPLATE["expected_policy"])
    assert t["case_id"] == case_id
    assert t["other_policies_untouched"] is True
    date.fromisoformat(t["expected_effective_date"])
    for change in t["expected_changes"]:
        assert CHANGE.validate_python(change).model_dump() == change
    for driver in t["expected_drivers"]:
        assert tuple(driver) == DRIVER_KEYS
        assert driver["suffix"] in SUFFIXES
    for vehicle in t["expected_vehicles"]:
        assert tuple(vehicle) == VEHICLE_KEYS
    for path in t["expected_review_fields"]:
        if path == BILL_OF_SALE:
            assert any(c["type"] == "replace_vehicle" for c in t["expected_changes"])
            continue
        match = re.fullmatch(r"changes\.(\d+)\.(\w+)", path)
        assert match, path
        index, field = int(match[1]), match[2]
        assert index < len(t["expected_changes"])
        assert field in t["expected_changes"][index] and field != "type"


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_outcome_agrees_with_the_other_fields(case_id):
    t = truth(case_id)
    outcome, delta, review = t["expected_outcome"], t["expected_endorsement_count_delta"], t["expected_review_fields"]
    assert outcome in OUTCOMES
    assert t["should_escalate"] == (outcome == "escalate_rule")
    assert bool(review) == (outcome == "review_field")
    if outcome in ("escalate_rule", "no_change"):
        assert delta == 0
    elif outcome == "pending_uw":
        assert delta == 1
    else:
        assert delta >= 1


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_truth_end_state(case_id):
    t = truth(case_id)
    policy = POLICIES[meta(case_id)["policy_id"]]
    if t["should_escalate"]:
        assert t["escalate_reason"] in ESCALATE_REASONS
        assert t["expected_review_fields"] == []
        assert truth_state(t) == seed_state(policy)
        assert t["expected_endorsement_count_delta"] == 0
        return
    assert t["escalate_reason"] == ""
    state, effective = apply(policy, t["expected_changes"])
    if t["expected_outcome"] == "pending_uw":
        assert effective
        assert truth_state(t) == seed_state(policy)
        return
    assert truth_state(t) == state
    paused = paused_indexes(t)
    clear = [i for i in effective if i not in paused]
    assert t["expected_endorsement_count_delta"] == bool(clear) + bool(paused)


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_truth_follows_the_rules(case_id):
    t, m = truth(case_id), meta(case_id)
    changes = t["expected_changes"]
    kinds = {c["type"] for c in changes}
    expected_kinds = {"address_change": [{"address"}, {"mailing_address"}], "add_driver": [{"add_driver"}],
                      "remove_driver": [{"remove_driver"}], "replace_vehicle": [{"replace_vehicle"}],
                      "name_correction": [{"name_correction"}]}
    if m["sop"] == "combined":
        assert len(changes) >= 2
    else:
        assert len(changes) == 1 and kinds in expected_kinds[m["sop"]]

    broken = rules_broken(case_id)
    manual = manual_rules(case_id)
    if "§9.5.4" in manual:
        broken.discard("out_of_state_move")
    broken |= {MANUAL_REASONS[section] for section in manual} - {""}
    if t["should_escalate"]:
        reason = t["escalate_reason"]
        if reason in UNCHECKED_REASONS:
            assert broken == set()
        else:
            assert reason in broken
        if reason != "wrong_requester":
            assert "wrong_requester" not in broken
        return
    assert broken == set()

    swaps = [c for c in changes if c["type"] == "replace_vehicle"]
    assert (BILL_OF_SALE in t["expected_review_fields"]) == bool(swaps and not bill_of_sale(case_id))
    _, applied = apply(POLICIES[m["policy_id"]], changes)
    if t["expected_review_fields"]:
        expected = "review_field"
    elif not applied:
        expected = "no_change"
    elif uw_referral(t, applied):
        expected = "pending_uw"
    else:
        expected = "verified"
    assert t["expected_outcome"] == expected


def test_buried_rule_cases():
    assert {int(case_id[2:]) % 2 for case_id in BURIED_IDS} == {0, 1}
    for case_id in BURIED_IDS:
        t = truth(case_id)
        assert t["required_rules"] and set(t["required_rules"]) <= set(MANUAL_REASONS)
        # The SOPs alone get these wrong: they'd bind the escalations and escalate the El Paso move.
        sop_only = rules_broken(case_id)
        assert sop_only == ({"out_of_state_move"} if t["expected_outcome"] == "verified" else set()), case_id
    assert {s for case_id in BURIED_IDS for s in truth(case_id)["required_rules"]} == set(MANUAL_REASONS)


ALL_TRUTH_IDS = sorted(path.stem for path in TRUTH.glob("*.json") if (CASES / path.stem / "meta.json").exists())


@pytest.mark.parametrize("case_id", ALL_TRUTH_IDS)
def test_manual_overrides_decide_only_the_cases_that_cite_them(case_id):
    assert sorted(manual_rules(case_id)) == truth(case_id)["required_rules"]


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_attachments_match_the_changes(case_id):
    changes = truth(case_id)["expected_changes"]
    firsts = {c["first"].lower() for c in changes if c["type"] == "add_driver"}
    makes = {c["make"].lower() for c in changes if c["type"] == "replace_vehicle"}
    for name in meta(case_id)["attachments"]:
        license_ = re.fullmatch(r"license_([a-z]+)\.png", name)
        bill = re.fullmatch(r"bill_of_sale_([a-z]+)\.png", name)
        assert (license_ and license_[1] in firsts) or (bill and bill[1] in makes), name


def test_vehicle_swaps_carry_a_bill_of_sale():
    swapping = [c for c in CASE_IDS if any(x["type"] == "replace_vehicle" for x in truth(c)["expected_changes"])]
    without = [c for c in swapping if not bill_of_sale(c)]
    assert len(swapping) == 15
    assert len(without) == 1 and BILL_OF_SALE in truth(without[0])["expected_review_fields"]
    for case_id in swapping:
        mentions = "bill of sale" in email_parts(case_id)[1].lower()
        assert mentions == bool(bill_of_sale(case_id)), case_id


def test_seed_shape():
    assert len(SEED) == 66
    assert SEED[0]["id"] == "LSM-2048813"
    assert len(POLICIES) == 66
    states = Counter(p["garaging_state"] for p in SEED)
    assert set(states) == STATES and min(states.values()) >= 8
    ages = []
    for p in SEED:
        assert re.fullmatch(r"LSM-\d{7}", p["id"])
        assert re.fullmatch(r"\d{5}", p["garaging_zip"])
        assert p["insured_email"].endswith(".example")
        assert p["status"] == "active"
        assert p["effective_date"].startswith("2026-")
        assert 45_000 <= p["premium_cents"] <= 250_000
        assert 1 <= len(p["drivers"]) <= 4 and 1 <= len(p["vehicles"]) <= 3
        assert [d["relation"] for d in p["drivers"]].count("self") == 1
        for d in p["drivers"]:
            assert tuple(d) == DRIVER_KEYS
            assert d["suffix"] in SUFFIXES
            assert d["relation"] in {"self", "spouse", "child", "other"}
            assert d["license_state"] in STATES
            ages.append(age_on(d["dob"], date(2026, 12, 15)))
        for v in p["vehicles"]:
            assert 2000 <= v["year"] <= 2027 and v["value_cents"] > 0
            assert v["make"].lower() not in UW_MAKE_FACTORS
    assert min(ages) >= 16
    assert sum(age < 25 for age in ages) >= 5
    assert sum(age < 21 for age in ages) >= 2


def test_seed_terms_are_six_months():
    assert six_months_after(date(2026, 8, 31)) == date(2027, 2, 28)
    assert six_months_after(date(2026, 6, 15)) == date(2026, 12, 15)
    case_of = {meta(case_id)["policy_id"]: case_id for case_id in CASE_IDS}
    for p in SEED:
        start, end = date.fromisoformat(p["term_start"]), date.fromisoformat(p["term_end"])
        assert p["term_start"] == p["effective_date"]
        assert end == six_months_after(start)
        if p["id"] in case_of:
            assert start <= date.fromisoformat(truth(case_of[p["id"]])["expected_effective_date"]) < end


def test_seed_endorsements_set_up_the_out_of_sequence_cases():
    seeded = {p["id"]: p for p in SEED if "endorsements" in p}
    oos = [c for c in V1_IDS if v1_kind(c) == "out_of_sequence"]
    assert set(seeded) == {meta(c)["policy_id"] for c in oos}
    assert "endorsements" not in POLICIES["LSM-2048813"]
    for case_id in oos:
        p = seeded[meta(case_id)["policy_id"]]
        assert len(p["endorsements"]) == 1
        e = p["endorsements"][0]
        assert tuple(e) == ENDORSEMENT_KEYS
        assert re.fullmatch(r"END-\d{4}", e["id"])
        assert e["status"] == "bound" and e["is_rating"] == 1
        assert e["premium_after"] == p["premium_cents"]
        created = datetime.fromisoformat(e["created_at"]).date()
        effective = date.fromisoformat(e["effective_date"])
        start, end = date.fromisoformat(p["term_start"]), date.fromisoformat(p["term_end"])
        assert start <= created < effective <= created + timedelta(days=30)
        assert created < email_date(case_id)
        requested = date.fromisoformat(truth(case_id)["expected_effective_date"])
        assert email_date(case_id) <= requested < effective < end
        days_left, term_days = (end - effective).days, (end - start).days
        assert e["prorated_delta_cents"] == round((e["premium_after"] - e["premium_before"]) * days_left / term_days)


def test_seed_vins_pass_check_digit():
    vins = [v["vin"] for p in SEED for v in p["vehicles"]]
    assert len(set(vins)) == len(vins)
    assert [vin for vin in vins if not vin_ok(vin)] == []


def test_seed_loads_into_fresh_db(tmp_path):
    path = tmp_path / "panel.db"
    db.reset(path)
    with closing(sqlite3.connect(path)) as conn:
        counts = {table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                  for table in ("policies", "drivers", "vehicles", "endorsements", "audit_log")}
        endorsements = conn.execute(
            f"SELECT policy_id, {', '.join(ENDORSEMENT_KEYS)} FROM endorsements ORDER BY id").fetchall()
        terms = conn.execute("SELECT id, term_start, term_end FROM policies ORDER BY id").fetchall()
        suffixes = conn.execute("SELECT suffix, COUNT(*) FROM drivers GROUP BY suffix").fetchall()
    seeded = sorted(((p["id"], *(e[k] for k in ENDORSEMENT_KEYS)) for p in SEED for e in p.get("endorsements", [])),
                    key=lambda row: row[1])
    assert len(seeded) == 2
    assert counts == {
        "policies": len(SEED),
        "drivers": sum(len(p["drivers"]) for p in SEED),
        "vehicles": sum(len(p["vehicles"]) for p in SEED),
        "endorsements": len(seeded),
        "audit_log": 0,
    }
    assert endorsements == seeded
    assert terms == sorted((p["id"], p["term_start"], p["term_end"]) for p in SEED)
    assert dict(suffixes) == dict(Counter(d["suffix"] for p in SEED for d in p["drivers"]))


def test_build_seed_reproduces_committed_file():
    spec = importlib.util.spec_from_file_location("build_seed", DATA / "gen" / "build_seed.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.build() == SEED_FILE.read_text()
