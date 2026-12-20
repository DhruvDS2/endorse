import copy
import json
import re
import shutil
from pathlib import Path
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from api import app as core

router = APIRouter()

TRUTH_DIR = core.ROOT / "data" / "truth"
SEED_PATH = core.ROOT / "data" / "seed" / "policies.json"

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "case" / "truth.json"
GARAGING = ("garaging_street", "garaging_city", "garaging_state", "garaging_zip")
MAILING = ("mailing_street", "mailing_city", "mailing_state", "mailing_zip")
DRIVER_KEYS = ("first", "last", "suffix", "dob", "license_no", "license_state", "relation")
VEHICLE_KEYS = ("vin", "year", "make", "model")


def same_name(driver, first, last):
    return driver["first"].lower() == first.lower() and driver["last"].lower() == last.lower()


def apply_changes(policy, changes):
    policy = copy.deepcopy(policy)
    for key in MAILING:
        policy.setdefault(key, policy[key.replace("mailing", "garaging")])
    for change in changes:
        kind = change["type"]
        if kind in ("address", "mailing_address"):
            prefix = "garaging" if kind == "address" else "mailing"
            for part in ("street", "city", "state", "zip"):
                policy[f"{prefix}_{part}"] = change[part]
        elif kind == "add_driver":
            policy["drivers"].append({k: change.get(k, "") for k in DRIVER_KEYS})
        elif kind == "remove_driver":
            policy["drivers"] = [d for d in policy["drivers"] if not same_name(d, change["first"], change["last"])]
        elif kind == "replace_vehicle":
            new = {"vin": change["new_vin"], "year": change["year"], "make": change["make"], "model": change["model"]}
            for i, v in enumerate(policy["vehicles"]):
                if v["vin"] == change["old_vin"]:
                    break
            else:
                old = (change.get("old_year"), change.get("old_make"), change.get("old_model"))
                i = next((i for i, v in enumerate(policy["vehicles"]) if (v["year"], v["make"], v["model"]) == old), None)
            if i is None:
                policy["vehicles"].append(new)
            else:
                policy["vehicles"][i] = {**policy["vehicles"][i], **new}
        elif kind == "name_correction":
            for d in policy["drivers"]:
                if same_name(d, change["driver_first"], change["driver_last"]):
                    d["first"], d["last"], d["suffix"] = change["new_first"], change["new_last"], change["new_suffix"]
                    break
    return policy


def apply_fields(request, fields):
    data = request.model_dump()
    for path, value in fields.items():
        parts = path.split(".")
        if len(parts) == 1:
            data[parts[0]] = value
        else:
            target = data["changes"][int(parts[1])]
            if isinstance(target.get(parts[2]), int) and not isinstance(target.get(parts[2]), bool):
                value = int(value)
            target[parts[2]] = value
    return type(request).model_validate(data)


def build_truth(reg_id, review, request, policy):
    action, note = review["action"], review["note"]
    truth = json.loads(TEMPLATE.read_text())
    truth["case_id"] = reg_id
    changes = []
    if request:
        request = apply_fields(request, review["fields"]) if action != "reject" else request
        changes = request.model_dump()["changes"]
        truth["expected_effective_date"] = request.effective_date
    truth["expected_changes"] = changes
    if action == "reject":
        truth.update(should_escalate=True, escalate_reason=note or "reviewer_hand_off",
                     expected_outcome="escalate_rule", expected_endorsement_count_delta=0)
        state = apply_changes(policy, [])
    else:
        truth["expected_outcome"] = "review_field" if action == "fix" else "verified"
        truth["expected_review_fields"] = list(review["fields"]) if action == "fix" else []
        state = apply_changes(policy, changes)
    truth["expected_policy"] = {k: state[k] for k in GARAGING + MAILING}
    truth["expected_drivers"] = [{k: d.get(k, "") for k in DRIVER_KEYS} for d in state["drivers"]]
    truth["expected_vehicles"] = [{k: v[k] for k in VEHICLE_KEYS} for v in state["vehicles"]]
    return truth


@router.post("/api/cases/{case_id}/save-as-test")
def save_as_test(case_id: str):
    if not re.fullmatch(r"C-\d{4}", case_id):
        raise HTTPException(404, "no such case")
    source = core.case_dir(case_id)
    review = core.review_state(case_id)
    if not review or review["action"] not in ("approve", "fix", "reject"):
        raise HTTPException(409, "no reviewer action stored for this case yet")
    meta = core.read_json(source / "meta.json") or {}
    request = core.load_request(case_id, core.load_run(None))
    if review["action"] != "reject" and not request:
        raise HTTPException(409, "no change request found for this case")
    policy = next((p for p in json.loads(SEED_PATH.read_text()) if p["id"] == meta.get("policy_id")), None)
    if not policy:
        raise HTTPException(409, "case policy not found in seed")
    reg_id = f"reg_{case_id}"
    truth = build_truth(reg_id, review, request, policy)
    target = core.CASES_DIR / reg_id
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    shutil.copy(source / "email.txt", target / "email.txt")
    if (source / "attachments").is_dir():
        shutil.copytree(source / "attachments", target / "attachments")
    (target / "meta.json").write_text(json.dumps({**meta, "case_id": reg_id}, indent=2) + "\n")
    TRUTH_DIR.mkdir(parents=True, exist_ok=True)
    (TRUTH_DIR / f"{reg_id}.json").write_text(json.dumps(truth, indent=2) + "\n")
    return {"case_id": reg_id, "expected_outcome": truth["expected_outcome"],
            "saved_at": datetime.now(timezone.utc).isoformat()}


@router.get("/api/regression")
def regression():
    folders = sorted(p.name for p in core.CASES_DIR.glob("reg_*") if p.is_dir())
    return {"saved": len(folders), "cases": [{"case_id": f, "source": f[4:]} for f in folders]}
