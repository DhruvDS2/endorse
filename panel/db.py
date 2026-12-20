import json
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "contracts" / "schema.sql"
SEED = ROOT / "data" / "seed" / "policies.json"


def db_path():
    return os.environ.get("PANEL_DB") or "data/panel.db"


def connect():
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    return conn


def reset(path=None):
    path = Path(path or db_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.executescript(SCHEMA.read_text())
        for policy in json.loads(SEED.read_text()):
            policy = dict(policy)
            drivers = policy.pop("drivers", [])
            vehicles = policy.pop("vehicles", [])
            endorsements = policy.pop("endorsements", [])
            _insert(conn, "policies", policy)
            for driver in drivers:
                _insert(conn, "drivers", {**driver, "policy_id": policy["id"]})
            for vehicle in vehicles:
                _insert(conn, "vehicles", {**vehicle, "policy_id": policy["id"]})
            for endorsement in endorsements:
                _insert(conn, "endorsements", {**endorsement, "policy_id": policy["id"]})
        conn.commit()
    finally:
        conn.close()


def _insert(conn, table, row):
    cols = ", ".join(row)
    marks = ", ".join("?" for _ in row)
    conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", list(row.values()))
