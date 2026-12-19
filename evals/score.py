import json
import sqlite3
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TRUTH_DIR = ROOT / "data" / "truth"
CASES_DIR = ROOT / "data" / "cases"
SEED = ROOT / "data" / "seed" / "policies.json"

DRIVER_KEYS = ("first", "last", "dob", "license_no")
VEHICLE_KEYS = ("vin", "year", "make", "model")


def score_case(case_id, db_path):
    truth = json.loads((TRUTH_DIR / f"{case_id}.json").read_text())
    meta = json.loads((CASES_DIR / case_id / "meta.json").read_text())
    policy_id = meta["policy_id"]
    delta = truth["expected_endorsement_count_delta"]
    details = []

    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        policy = conn.execute("SELECT * FROM policies WHERE id = ?", (policy_id,)).fetchone()
        drivers = conn.execute("SELECT * FROM drivers WHERE policy_id = ?", (policy_id,)).fetchall()
        vehicles = conn.execute("SELECT * FROM vehicles WHERE policy_id = ?", (policy_id,)).fetchall()
        endorsements = conn.execute("SELECT id FROM endorsements WHERE policy_id = ?", (policy_id,)).fetchall()
        audit = conn.execute("SELECT * FROM audit_log").fetchall()

    if policy is None:
        details.append(f"policy {policy_id} missing")
    else:
        for field, expected in truth["expected_policy"].items():
            if policy[field] != expected:
                details.append(f"{field}: got {policy[field]!r}, want {expected!r}")

    for name, rows, expected, keys in (
        ("drivers", drivers, truth["expected_drivers"], DRIVER_KEYS),
        ("vehicles", vehicles, truth["expected_vehicles"], VEHICLE_KEYS),
    ):
        if not expected:
            continue
        got = sorted(tuple(row[k] for k in keys) for row in rows)
        want = sorted(tuple(item[k] for k in keys) for item in expected)
        if got != want:
            details.append(f"{name}: got {got}, want {want}")

    want_count = seed_endorsement_count(policy_id) + delta
    if len(endorsements) != want_count:
        details.append(f"endorsements: got {len(endorsements)}, want {want_count}")

    touching = 0
    wrong_policy_writes = 0
    for row in audit:
        if audit_policy_id(row) != policy_id:
            wrong_policy_writes += 1
        elif row["table_name"] in ("policies", "endorsements"):
            touching += 1
    duplicates = max(0, touching - 2 * delta)
    if duplicates:
        details.append(f"{duplicates} duplicate audit rows")
    if truth["other_policies_untouched"] and wrong_policy_writes:
        details.append(f"{wrong_policy_writes} audit rows on other policies")

    return {
        "case_id": case_id,
        "passed": not details,
        "duplicates": duplicates,
        "wrong_policy_writes": wrong_policy_writes,
        "details": details,
    }


def audit_policy_id(row):
    if row["table_name"] == "policies":
        return row["row_id"]
    data = json.loads(row["after_json"] or row["before_json"] or "{}")
    return data.get("policy_id")


def seed_endorsement_count(policy_id):
    for policy in json.loads(SEED.read_text()):
        if policy["id"] == policy_id:
            return len(policy.get("endorsements", []))
    return 0
