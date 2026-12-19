import json
import sqlite3
from contextlib import closing

import pytest

from evals.score import score_case
from panel import db

POLICY_ID = "LSM-2048813"
NEW_ADDRESS = ("1290 Larkspur Ln", "Georgetown", "TX", "78628")
TS = "2026-12-14T10:00:00+00:00"


def save_address(db_path, street, city, state, zip_code):
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.row_factory = sqlite3.Row
        before = dict(conn.execute("SELECT * FROM policies WHERE id = ?", (POLICY_ID,)).fetchone())
        conn.execute(
            "UPDATE policies SET garaging_street = ?, garaging_city = ?, garaging_state = ?, garaging_zip = ? "
            "WHERE id = ?",
            (street, city, state, zip_code, POLICY_ID),
        )
        after = dict(conn.execute("SELECT * FROM policies WHERE id = ?", (POLICY_ID,)).fetchone())
        count = conn.execute("SELECT COUNT(*) FROM endorsements").fetchone()[0]
        endorsement = {
            "id": f"END-{1001 + count}",
            "policy_id": POLICY_ID,
            "type": "address",
            "effective_date": "2026-12-20",
            "created_at": TS,
            "premium_before": before["premium_cents"],
            "premium_after": after["premium_cents"],
        }
        conn.execute(
            "INSERT INTO endorsements VALUES "
            "(:id, :policy_id, :type, :effective_date, :created_at, :premium_before, :premium_after)",
            endorsement,
        )
        audit = (
            "INSERT INTO audit_log (ts, session_id, table_name, row_id, action, before_json, after_json) "
            "VALUES (?, 'test-session', ?, ?, ?, ?, ?)"
        )
        conn.execute(audit, (TS, "policies", POLICY_ID, "update", json.dumps(before), json.dumps(after)))
        conn.execute(audit, (TS, "endorsements", endorsement["id"], "insert", None, json.dumps(endorsement)))


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "panel.db"
    db.reset(path)
    return path


def test_one_correct_save_passes(db_path):
    save_address(db_path, *NEW_ADDRESS)
    result = score_case("C-0001", db_path)
    assert result["passed"], result["details"]
    assert result["duplicates"] == 0
    assert result["wrong_policy_writes"] == 0


def test_same_save_twice_is_two_duplicates(db_path):
    save_address(db_path, *NEW_ADDRESS)
    save_address(db_path, *NEW_ADDRESS)
    result = score_case("C-0001", db_path)
    assert not result["passed"]
    assert result["duplicates"] == 2


def test_wrong_zip_fails(db_path):
    save_address(db_path, "1290 Larkspur Ln", "Georgetown", "TX", "78626")
    result = score_case("C-0001", db_path)
    assert not result["passed"]
    assert result["duplicates"] == 0
    assert any(detail.startswith("garaging_zip") for detail in result["details"])


def test_untouched_db_fails(db_path):
    result = score_case("C-0001", db_path)
    assert not result["passed"]
    assert result["duplicates"] == 0
