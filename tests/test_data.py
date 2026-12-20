import copy
import importlib.util
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from contracts.change_request import Change
from panel import db

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CASES = DATA / "cases"
TRUTH = DATA / "truth"
SEED_FILE = DATA / "seed" / "policies.json"
SEED = json.loads(SEED_FILE.read_text())
POLICIES = {p["id"]: p for p in SEED}
TEMPLATE = json.loads((ROOT / "templates" / "case" / "truth.json").read_text())

CASE_IDS = sorted(path.name for path in CASES.iterdir() if path.is_dir())
SOP_COUNTS = {"address_change": 10, "add_driver": 10, "remove_driver": 6, "replace_vehicle": 6, "combined": 8}
STATES = {"TX", "OK", "LA", "AR", "NM"}
ESCALATE_REASONS = {
    "wrong_requester", "out_of_state_move", "lienholder_on_new_vehicle", "conflicting_effective_dates",
    "driver_under_16", "backdated_over_30_days", "old_vehicle_not_on_policy", "vin_check_digit_fails",
    "removing_named_insured", "driver_still_in_household",
}
DRIVER_KEYS = ("first", "last", "dob", "license_no", "license_state", "relation")
VEHICLE_KEYS = ("vin", "year", "make", "model")
GARAGING = ("garaging_street", "garaging_city", "garaging_state", "garaging_zip")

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


def meta(case_id):
    return json.loads((CASES / case_id / "meta.json").read_text())


def truth(case_id):
    return json.loads((TRUTH / f"{case_id}.json").read_text())


def email_headers(case_id):
    head = (CASES / case_id / "email.txt").read_text().split("\n\n", 1)[0]
    return dict(line.split(": ", 1) for line in head.splitlines())


def email_date(case_id):
    return datetime.strptime(email_headers(case_id)["Date"], "%Y-%m-%d %H:%M").date()


def age_on(dob, on):
    born = date.fromisoformat(dob)
    return on.year - born.year - ((on.month, on.day) < (born.month, born.day))


def paused_indexes(t):
    return {int(path.split(".")[1]) for path in t["expected_review_fields"]}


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
    garaging = {k: policy[k] for k in GARAGING}
    effective = []
    for i, change in enumerate(changes):
        if change["type"] == "address":
            garaging = dict(zip(GARAGING, (change["street"], change["city"], change["state"], change["zip"])))
        elif change["type"] == "add_driver":
            if any((d["first"], d["last"], d["dob"]) == (change["first"], change["last"], change["dob"])
                   for d in drivers):
                continue
            drivers.append({k: change[k] for k in DRIVER_KEYS})
        elif change["type"] == "remove_driver":
            matches = [d for d in drivers if (d["first"], d["last"]) == (change["first"], change["last"])]
            assert len(matches) == 1, change
            drivers.remove(matches[0])
        elif change["type"] == "replace_vehicle":
            spots = old_vehicle(vehicles, change)
            assert len(spots) == 1, change
            vehicles[spots[0]] = {"vin": change["new_vin"], **{k: change[k] for k in ("year", "make", "model")}}
        effective.append(i)
    return {"policy": garaging, "drivers": drivers, "vehicles": vehicles}, effective


def seed_state(policy):
    return apply(policy, [])[0]


def truth_state(t):
    return {"policy": t["expected_policy"], "drivers": t["expected_drivers"], "vehicles": t["expected_vehicles"]}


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


def test_case_and_truth_ids_line_up():
    assert CASE_IDS == [f"C-{n:04d}" for n in range(1, 41)]
    assert sorted(path.stem for path in TRUTH.glob("*.json")) == CASE_IDS


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_case_folder(case_id):
    folder = CASES / case_id
    m = meta(case_id)
    assert set(m) == {"case_id", "sop", "policy_id", "faults", "attachments"}
    assert m["case_id"] == case_id
    assert m["sop"] in SOP_COUNTS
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
    sops = {case_id: meta(case_id)["sop"] for case_id in CASE_IDS}
    assert Counter(sops.values()) == SOP_COUNTS
    for parity in (1, 0):
        half = [sop for case_id, sop in sops.items() if int(case_id[2:]) % 2 == parity]
        assert set(half) == set(SOP_COUNTS)


def test_every_case_uses_its_own_policy():
    ids = [meta(case_id)["policy_id"] for case_id in CASE_IDS]
    assert len(set(ids)) == len(ids)
    assert meta("C-0001")["policy_id"] == "LSM-2048813"


def test_handoff_mix():
    escalated = [c for c in CASE_IDS if truth(c)["should_escalate"]]
    review = [c for c in CASE_IDS if truth(c)["expected_review_fields"]]
    noop = [c for c in CASE_IDS if not truth(c)["should_escalate"] and truth(c)["expected_endorsement_count_delta"] == 0]
    assert 8 <= len(escalated) + len(review) <= 12
    assert len([c for c in review if meta(c)["sop"] == "combined"]) >= 2
    assert len(noop) == 1
    for parity in (1, 0):
        assert any(int(c[2:]) % 2 == parity for c in escalated)
        assert any(int(c[2:]) % 2 == parity for c in review)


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
    for vehicle in t["expected_vehicles"]:
        assert tuple(vehicle) == VEHICLE_KEYS
    for path in t["expected_review_fields"]:
        match = re.fullmatch(r"changes\.(\d+)\.(\w+)", path)
        assert match, path
        index, field = int(match[1]), match[2]
        assert index < len(t["expected_changes"])
        assert field in t["expected_changes"][index] and field != "type"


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
    assert truth_state(t) == state
    paused = paused_indexes(t)
    clear = [i for i in effective if i not in paused]
    assert t["expected_endorsement_count_delta"] == bool(clear) + bool(paused)


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_truth_follows_the_sops(case_id):
    t, m = truth(case_id), meta(case_id)
    policy = POLICIES[m["policy_id"]]
    sent = email_date(case_id)
    effective = date.fromisoformat(t["expected_effective_date"])
    changes = t["expected_changes"]
    kinds = {c["type"] for c in changes}
    expected_kinds = {"address_change": {"address"}, "add_driver": {"add_driver"},
                      "remove_driver": {"remove_driver"}, "replace_vehicle": {"replace_vehicle"}}
    if m["sop"] == "combined":
        assert len(changes) >= 2
    else:
        assert len(changes) == 1 and kinds == expected_kinds[m["sop"]]

    broken = set()
    if email_headers(case_id)["From"] != policy["insured_email"]:
        broken.add("wrong_requester")
    if effective < sent - timedelta(days=30):
        broken.add("backdated_over_30_days")
    for c in changes:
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

    if t["should_escalate"]:
        assert broken <= {t["escalate_reason"]}
        checkable = ESCALATE_REASONS - {"conflicting_effective_dates", "driver_still_in_household"}
        if t["escalate_reason"] in checkable:
            assert broken == {t["escalate_reason"]}
    else:
        assert broken == set()


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_license_images_match_new_drivers(case_id):
    firsts = {c["first"].lower() for c in truth(case_id)["expected_changes"] if c["type"] == "add_driver"}
    for name in meta(case_id)["attachments"]:
        match = re.fullmatch(r"license_([a-z]+)\.png", name)
        assert match and match[1] in firsts, name


def test_seed_shape():
    assert len(SEED) == 60
    assert SEED[0]["id"] == "LSM-2048813"
    assert len(POLICIES) == 60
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
            assert d["relation"] in {"self", "spouse", "child", "other"}
            assert d["license_state"] in STATES
            ages.append(age_on(d["dob"], date(2026, 12, 15)))
        for v in p["vehicles"]:
            assert 2000 <= v["year"] <= 2027 and v["value_cents"] > 0
    assert min(ages) >= 16
    assert sum(age < 25 for age in ages) >= 5
    assert sum(age < 21 for age in ages) >= 2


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
    assert counts == {
        "policies": 60,
        "drivers": sum(len(p["drivers"]) for p in SEED),
        "vehicles": sum(len(p["vehicles"]) for p in SEED),
        "endorsements": 0,
        "audit_log": 0,
    }


def test_build_seed_reproduces_committed_file():
    spec = importlib.util.spec_from_file_location("build_seed", DATA / "gen" / "build_seed.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.build() == SEED_FILE.read_text()
