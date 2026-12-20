import json
import re
import shutil
from datetime import date, datetime

import pytest
import yaml

from contracts.change_request import ChangeRequest
from evals import gen_from_sop as gen

SEED = {p["id"]: p for p in json.loads(gen.SEED_FILE.read_text())}
TEMPLATE = json.loads(gen.TEMPLATE_FILE.read_text())
SOPS = gen.sop_names()
CASE_IDS = sorted(p.name for p in (gen.DATA_DIR / "cases").glob("sop_*") if p.is_dir())
REVIEW_PATH = re.compile(r"changes\.(\d+)\.(\w+)|documents\.bill_of_sale")


def load(case_id, root=gen.DATA_DIR):
    meta = json.loads((root / "cases" / case_id / "meta.json").read_text())
    truth = json.loads((root / "truth" / f"{case_id}.json").read_text())
    return meta, truth


def headers(case_id):
    head = (gen.DATA_DIR / "cases" / case_id / "email.txt").read_text().split("\n\n", 1)[0]
    return dict(line.split(": ", 1) for line in head.splitlines())


def sent_on(case_id):
    return datetime.strptime(headers(case_id)["Date"], "%Y-%m-%d %H:%M").date()


def age_on(dob, on):
    born = date.fromisoformat(dob)
    return on.year - born.year - ((on.month, on.day) < (born.month, born.day))


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


@pytest.fixture
def tmp_repo(tmp_path):
    shutil.copytree(gen.SOPS_DIR, tmp_path / "sops")
    return tmp_path / "sops", tmp_path / "data"


@pytest.mark.parametrize("sop", SOPS)
def test_sop_starts_with_front_matter(sop):
    text = (gen.SOPS_DIR / f"{sop}.md").read_text()
    assert text.startswith("---\n")
    head, found, prose = text[4:].partition("\n---\n")
    assert found and prose.strip()
    front = yaml.safe_load(head)
    assert front["sop"] == sop and front["rules"]
    ids = [rule["id"] for rule in front["rules"]]
    assert len(set(ids)) == len(ids)
    for rule in front["rules"]:
        assert set(rule) == {"id", "when", "outcome"}
        assert re.fullmatch(r"[a-z][a-z0-9]*(_[a-z0-9]+)*", rule["id"]) and rule["id"] != gen.HAPPY
        assert isinstance(rule["when"], str) and rule["when"].strip()
        assert rule["outcome"] in gen.OUTCOMES
    assert gen.rules(sop) == front["rules"]


def test_editing_the_prose_changes_no_rules_or_cases(tmp_repo, tmp_path):
    sops_dir, data_dir = tmp_repo
    gen.generate(sops_dir=sops_dir, data_dir=data_dir)
    before = snapshot(data_dir)
    edited = tmp_path / "edited"
    shutil.copytree(sops_dir, edited)
    for sop in SOPS:
        path = edited / f"{sop}.md"
        front = path.read_text().partition("\n---\n")[0]
        path.write_text(f"{front}\n---\n# {sop}, rewritten\n\nNew wording.\n\n---\n\nid: not_a_rule\noutcome: verified\n")
        assert gen.rules(sop, edited) == gen.rules(sop, sops_dir)
    gen.generate(sops_dir=edited, data_dir=data_dir)
    assert snapshot(data_dir) == before


@pytest.mark.parametrize("sop", SOPS)
def test_one_case_per_rule_plus_happy_path(sop):
    rule_ids = [r["id"] for r in gen.rules(sop)]
    assert set(rule_ids) <= gen.SHARED | gen.KNOWN[sop], "every rule needs a case template"
    expected = [gen.case_id(sop, rule) for rule in [gen.HAPPY, *rule_ids]]
    assert gen.cases_for(sop) == expected
    assert sorted(i for i in CASE_IDS if json.loads((gen.DATA_DIR / "cases" / i / "meta.json").read_text())["sop"]
                  == sop) == sorted(expected)


def test_committed_cases_match_the_generator(tmp_repo):
    sops_dir, data_dir = tmp_repo
    assert sorted(gen.generate(sops_dir=sops_dir, data_dir=data_dir)) == CASE_IDS
    committed = {}
    for case_id in CASE_IDS:
        folder = gen.DATA_DIR / "cases" / case_id
        committed |= {str(p.relative_to(gen.DATA_DIR)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
        committed[f"truth/{case_id}.json"] = (gen.DATA_DIR / "truth" / f"{case_id}.json").read_bytes()
    assert snapshot(data_dir) == committed, "stale sop_* cases: run make sop-tests"


def test_generate_twice_gives_the_same_bytes(tmp_repo):
    sops_dir, data_dir = tmp_repo
    first = gen.generate(sops_dir=sops_dir, data_dir=data_dir)
    before = snapshot(data_dir)
    assert gen.generate(sops_dir=sops_dir, data_dir=data_dir) == first
    assert snapshot(data_dir) == before


def test_removing_a_rule_deletes_only_its_case(tmp_repo):
    sops_dir, data_dir = tmp_repo
    gen.generate(sops_dir=sops_dir, data_dir=data_dir)
    for other in ("C-0001", "reg_C-0001_1"):
        (data_dir / "cases" / other).mkdir()
        (data_dir / "truth" / f"{other}.json").write_text("{}")
    path = sops_dir / "add_driver.md"
    path.write_text("".join(line for line in path.read_text().splitlines(keepends=True)
                            if "id: driver_under_16," not in line))

    gen.generate(sops=["add_driver"], sops_dir=sops_dir, data_dir=data_dir)
    gone = "sop_add_driver_driver_under_16"
    assert not (data_dir / "cases" / gone).exists() and not (data_dir / "truth" / f"{gone}.json").exists()
    assert (data_dir / "cases" / "sop_combined_driver_under_16").is_dir()
    assert (data_dir / "cases" / "sop_add_driver_driver_16_to_17").is_dir()
    for other in ("C-0001", "reg_C-0001_1"):
        assert (data_dir / "cases" / other).is_dir() and (data_dir / "truth" / f"{other}.json").exists()
    assert gone not in gen.cases_for("add_driver", sops_dir, data_dir)

    (sops_dir / "remove_driver.md").unlink()
    gen.generate(sops_dir=sops_dir, data_dir=data_dir)
    assert not list((data_dir / "cases").glob("sop_remove_driver_*"))
    assert not list((data_dir / "truth").glob("sop_remove_driver_*"))


def test_front_matter_is_checked(tmp_repo):
    sops_dir, _ = tmp_repo
    path = sops_dir / "add_driver.md"
    text = path.read_text()
    path.write_text(text.replace("outcome: no_change", "outcome: maybe"))
    with pytest.raises(ValueError, match="maybe"):
        gen.rules("add_driver", sops_dir)
    path.write_text(text.replace("id: driver_under_16,", "id: missing_dob,"))
    with pytest.raises(ValueError, match="missing_dob"):
        gen.rules("add_driver", sops_dir)
    path.write_text(gen.split_front_matter(text)[1])
    with pytest.raises(ValueError):
        gen.rules("add_driver", sops_dir)


def test_outcome_comes_from_the_front_matter(tmp_repo):
    sops_dir, data_dir = tmp_repo
    path = sops_dir / "add_driver.md"
    path.write_text(path.read_text().replace(
        "id: youthful_driver_under_21, when: \"the new driver is 18 to 20 (add, and flag youthful driver in notes)\", "
        "outcome: verified", "id: youthful_driver_under_21, when: \"the new driver is 18 to 20\", outcome: escalate_rule"))
    gen.generate(sops=["add_driver"], sops_dir=sops_dir, data_dir=data_dir)
    meta, truth = load("sop_add_driver_youthful_driver_under_21", data_dir)
    assert truth["expected_outcome"] == "escalate_rule" and truth["escalate_reason"] == "youthful_driver_under_21"
    assert len(truth["expected_drivers"]) == len(SEED[meta["policy_id"]]["drivers"])
    assert truth["expected_endorsement_count_delta"] == 0


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_case_and_truth_shape(case_id):
    meta, truth = load(case_id)
    folder = gen.DATA_DIR / "cases" / case_id
    assert list(meta) == ["case_id", "sop", "policy_id", "faults", "attachments"]
    assert meta["case_id"] == case_id and meta["sop"] in SOPS and meta["policy_id"] in SEED
    on_disk = sorted(p.name for p in (folder / "attachments").iterdir()) if (folder / "attachments").is_dir() else []
    assert meta["attachments"] == on_disk

    policy = SEED[meta["policy_id"]]
    head = headers(case_id)
    assert list(head) == ["From", "To", "Date", "Subject"]
    assert head["To"] == "service@lonestarmutual.example"
    assert (head["From"] == policy["insured_email"]) == (not case_id.endswith("_wrong_requester"))

    assert list(truth) == list(TEMPLATE) and list(truth["expected_policy"]) == list(TEMPLATE["expected_policy"])
    assert truth["case_id"] == case_id and truth["other_policies_untouched"] is True
    assert truth["expected_outcome"] in gen.OUTCOMES
    assert truth["should_escalate"] == (truth["expected_outcome"] == "escalate_rule")
    request = ChangeRequest(case_id=case_id, policy_id=meta["policy_id"], requester_email=head["From"],
                            effective_date=truth["expected_effective_date"], changes=truth["expected_changes"])
    assert [c.model_dump() for c in request.changes] == truth["expected_changes"]
    date.fromisoformat(truth["expected_effective_date"])
    for path in truth["expected_review_fields"]:
        match = REVIEW_PATH.fullmatch(path)
        assert match, path
        if match[1]:
            assert match[2] in truth["expected_changes"][int(match[1])] and match[2] != "type"
    assert bool(truth["expected_review_fields"]) == (truth["expected_outcome"] == "review_field")


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_truth_end_state(case_id):
    meta, truth = load(case_id)
    policy = SEED[meta["policy_id"]]
    outcome = truth["expected_outcome"]
    applied = truth["expected_changes"] if outcome in ("verified", "review_field") else []
    fields, drivers, vehicles = gen.end_state(policy, applied)
    assert truth["expected_policy"] == {k: fields[k] for k in TEMPLATE["expected_policy"]}
    assert truth["expected_drivers"] == drivers and truth["expected_vehicles"] == vehicles
    does_something = gen.end_state(policy, truth["expected_changes"]) != gen.end_state(policy, [])
    assert does_something == (outcome != "no_change" and not case_id.endswith("_old_vehicle_not_on_policy"))
    delta = truth["expected_endorsement_count_delta"]
    assert delta == {"escalate_rule": 0, "no_change": 0, "pending_uw": 1, "verified": 1}.get(outcome, delta)
    if outcome == "review_field":
        assert delta == (2 if len(truth["expected_changes"]) > 1 else 1)


def test_spot_checks():
    under_16 = load("sop_add_driver_driver_under_16")[1]
    assert under_16["expected_outcome"] == "escalate_rule" and under_16["escalate_reason"] == "driver_under_16"
    when = date.fromisoformat(under_16["expected_effective_date"])
    assert age_on(under_16["expected_changes"][0]["dob"], when) == 15

    teen = load("sop_add_driver_driver_16_to_17")[1]
    assert teen["expected_outcome"] == "pending_uw" and teen["expected_endorsement_count_delta"] == 1
    assert age_on(teen["expected_changes"][0]["dob"], date.fromisoformat(teen["expected_effective_date"])) == 17
    assert teen["expected_changes"][0]["first"] not in {d["first"] for d in teen["expected_drivers"]}

    for sop in SOPS:
        case_id = gen.case_id(sop, "effective_over_30_days_ahead")
        truth = load(case_id)[1]
        assert truth["expected_outcome"] == "escalate_rule"
        assert (date.fromisoformat(truth["expected_effective_date"]) - sent_on(case_id)).days == 45

    for case_id in CASE_IDS:
        truth, email = load(case_id)[1], (gen.DATA_DIR / "cases" / case_id / "email.txt").read_text()
        backdated = date.fromisoformat(truth["expected_effective_date"]) < sent_on(case_id)
        assert backdated == ("backdated" in case_id)
        assert bool(re.search(r"UW-\d{5}", email)) == case_id.endswith(("_backdated_with_approval",
                                                                       "_backdated_over_30_days"))


def test_vehicle_cases():
    for case_id in CASE_IDS:
        for change in load(case_id)[1]["expected_changes"]:
            if change["type"] == "replace_vehicle":
                vin = change["new_vin"]
                ok = len(vin) == 17 and gen.check_digit(vin) == vin[8]
                assert ok == (not case_id.endswith(("_vin_not_17_chars", "_vin_check_digit_fails"))), case_id
    pricey = load("sop_replace_vehicle_vehicle_over_80k")[1]
    assert pricey["expected_outcome"] == "pending_uw" and pricey["expected_changes"][0]["make"] == "Porsche"
    no_bill = load("sop_replace_vehicle_no_bill_of_sale")
    assert no_bill[0]["attachments"] == [] and no_bill[1]["expected_review_fields"] == ["documents.bill_of_sale"]
    assert load("sop_replace_vehicle_happy_path")[0]["attachments"] == ["bill_of_sale.txt"]
