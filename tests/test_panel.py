import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from panel import app as panel_app
from panel import db, faults, rating

PID = "LSM-2048813"


@pytest.fixture
def client(tmp_path, monkeypatch):
    path = tmp_path / "panel.db"
    monkeypatch.setenv("PANEL_DB", str(path))
    db.reset(path)
    monkeypatch.setattr(panel_app, "PANEL_USER", "agent")
    monkeypatch.setattr(panel_app, "PANEL_PASS", "pw")
    panel_app.SESSIONS.clear()
    c = TestClient(panel_app.app, follow_redirects=True)
    c.post("/login", data={"lgn_u": "agent", "lgn_p": "pw"})
    c.path = path
    return c


def query(client, sql, *args):
    conn = sqlite3.connect(client.path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


def start(client, tab):
    client.post(f"/policy/{PID}/start", data={"tab": tab})


def stage(client, kind, **data):
    return client.post(f"/policy/{PID}/stage/{kind}", data=data)


ADDRESS = {"ga_s1": "1 Main St", "ga_c2": "Georgetown", "ga_st3": "TX", "ga_z4": "78628", "end_eff_dt": "2026-12-20"}
DRIVER = {"dr_fn": "Kid", "dr_ln": "Whitcombe", "dr_dob": "2008-01-01", "dr_lic": "999", "dr_ls": "TX",
          "dr_rel": "child", "end_eff_dt": "2026-12-20"}


def audit_tables(client):
    return [r["table_name"] for r in query(client, "SELECT table_name FROM audit_log ORDER BY id")]


def test_login_fail_and_idle_expiry(client):
    other = TestClient(panel_app.app, follow_redirects=False)
    assert "Invalid username" in other.post("/login", data={"lgn_u": "agent", "lgn_p": "x"}).text
    assert other.get("/policies").status_code == 303
    sid = client.cookies.get("PDSESSID")
    panel_app.SESSIONS[sid]["seen"] -= 10_000
    assert client.get("/policies").url.path == "/login"


def test_search_by_id_name_and_email(client):
    for q in (PID, "Whitcombe", "dana.whitcombe@mailbox"):
        assert PID in client.get("/policies", params={"q": q}).text
    assert PID not in client.get("/policies", params={"q": "zzzz-nothing"}).text


def test_address_flow(client):
    start(client, "address")
    page = stage(client, "address", **ADDRESS)
    assert "Review Endorsement" in page.text and "1 Main St" in page.text
    done = client.post(f"/policy/{PID}/save")
    assert "Endorsement Saved" in done.text
    end = query(client, "SELECT * FROM endorsements")
    assert len(end) == 1 and end[0]["type"] == "address" and end[0]["premium_before"] == end[0]["premium_after"]
    assert query(client, "SELECT garaging_street FROM policies WHERE id = ?", PID)[0]["garaging_street"] == "1 Main St"
    assert audit_tables(client) == ["policies", "endorsements"]
    assert {r["session_id"] for r in query(client, "SELECT session_id FROM audit_log")} == {client.cookies.get("PDSESSID")}
    assert "END-" in client.get(f"/policy/{PID}?tab=history").text


def test_add_driver_raises_premium(client):
    start(client, "drivers")
    stage(client, "add_driver", **DRIVER)
    client.post(f"/policy/{PID}/save")
    end = query(client, "SELECT * FROM endorsements")[0]
    assert end["type"] == "add_driver" and end["premium_after"] > end["premium_before"]
    assert len(query(client, "SELECT * FROM drivers WHERE policy_id = ?", PID)) == 3
    assert sorted(audit_tables(client)) == ["drivers", "endorsements", "policies"]
    drv = [r for r in query(client, "SELECT * FROM audit_log") if r["table_name"] == "drivers"][0]
    assert json.loads(drv["after_json"])["policy_id"] == PID


def test_duplicate_driver_is_allowed(client):
    start(client, "drivers")
    page = stage(client, "add_driver", dr_fn="Dana", dr_ln="Whitcombe", dr_dob="1984-03-12", dr_lic="31847726",
                 dr_ls="TX", dr_rel="self", end_eff_dt="2026-12-20")
    assert "Review Endorsement" in page.text


def test_remove_driver(client):
    start(client, "drivers")
    spouse = query(client, "SELECT id FROM drivers WHERE relation = 'spouse' AND policy_id = ?", PID)[0]["id"]
    assert "Remove driver" in client.post(f"/policy/{PID}/driver/{spouse}/remove").text
    stage(client, "remove_driver", target_id=str(spouse), end_eff_dt="2026-12-20")
    client.post(f"/policy/{PID}/save")
    assert query(client, "SELECT * FROM endorsements")[0]["type"] == "remove_driver"
    assert not query(client, "SELECT * FROM drivers WHERE id = ?", spouse)
    assert sorted(audit_tables(client)) == ["drivers", "endorsements", "policies"]


def test_replace_vehicle(client):
    start(client, "vehicles")
    old = query(client, "SELECT * FROM vehicles WHERE policy_id = ?", PID)[0]
    stage(client, "replace_vehicle", target_id=str(old["id"]), vh_vin="5YJ3E1EA7NF000001", vh_yr="2025",
          vh_mk="Tesla", vh_md="Model 3", end_eff_dt="2026-12-20")
    client.post(f"/policy/{PID}/save")
    end = query(client, "SELECT * FROM endorsements")[0]
    assert end["type"] == "replace_vehicle" and end["premium_after"] > end["premium_before"]
    cars = query(client, "SELECT * FROM vehicles WHERE policy_id = ?", PID)
    assert [c["vin"] for c in cars] == ["5YJ3E1EA7NF000001"]
    assert cars[0]["value_cents"] == rating.vehicle_value(2025, "Tesla", "Model 3")
    assert sorted(audit_tables(client)) == ["endorsements", "policies", "vehicles", "vehicles"]


def test_combined(client):
    start(client, "address")
    stage(client, "address", **ADDRESS)
    stage(client, "add_driver", **DRIVER)
    client.post(f"/policy/{PID}/save")
    ends = query(client, "SELECT * FROM endorsements")
    assert len(ends) == 1 and ends[0]["type"] == "combined"
    assert sorted(audit_tables(client)) == ["drivers", "endorsements", "policies"]


def test_different_effective_date_is_rejected(client):
    start(client, "address")
    stage(client, "address", **ADDRESS)
    page = stage(client, "add_driver", **{**DRIVER, "end_eff_dt": "2026-12-25"})
    assert "ERR 0x2D" in page.text


@pytest.mark.parametrize("kind,data,err", [
    ("address", {**ADDRESS, "ga_st3": "Texas"}, "ERR 0x1A"),
    ("address", {**ADDRESS, "ga_z4": "786"}, "ERR 0x1B"),
    ("address", {**ADDRESS, "end_eff_dt": "12/20/2026"}, "ERR 0x1C"),
    ("address", {**ADDRESS, "ga_c2": ""}, "ERR 0x0E"),
    ("add_driver", {**DRIVER, "dr_dob": "1/1/2008"}, "ERR 0x1C"),
])
def test_validation_errors(client, kind, data, err):
    start(client, "address")
    assert err in stage(client, kind, **data).text
    assert not query(client, "SELECT * FROM endorsements")


def test_vin_must_be_17_chars(client):
    start(client, "vehicles")
    vid = query(client, "SELECT id FROM vehicles WHERE policy_id = ?", PID)[0]["id"]
    page = stage(client, "replace_vehicle", target_id=str(vid), vh_vin="SHORT", vh_yr="2025", vh_mk="Honda",
                 vh_md="Civic", end_eff_dt="2026-12-20")
    assert "ERR 0x1D" in page.text


def test_cancel_drops_draft(client):
    start(client, "address")
    stage(client, "address", **ADDRESS)
    client.post(f"/policy/{PID}/cancel")
    client.post(f"/policy/{PID}/save")
    assert not query(client, "SELECT * FROM endorsements")


def test_draft_dies_with_session(client):
    start(client, "address")
    stage(client, "address", **ADDRESS)
    client.get("/logout")
    client.post("/login", data={"lgn_u": "agent", "lgn_p": "pw"})
    client.post(f"/policy/{PID}/save")
    assert not query(client, "SELECT * FROM endorsements")


def test_rating_directions():
    policy = {"garaging_zip": "78664", "effective_date": "2026-09-01"}
    adults = [{"dob": "1984-03-12"}]
    cars = [{"value_cents": 1_850_000}]
    base = rating.rate(policy, adults, cars)
    assert rating.rate(policy, adults + [{"dob": "2008-01-01"}], cars) > base
    assert rating.rate({**policy, "garaging_zip": "78628"}, adults, cars) == base
    assert rating.rate({**policy, "garaging_zip": "70112"}, adults, cars) > base
    assert rating.rate(policy, adults, [{"value_cents": rating.vehicle_value(2025, "Tesla", "Model 3")}]) > base
    assert rating.rate({**policy, "garaging_zip": "10001"}, adults, cars) > 0


def test_false_fail_keeps_draft_and_second_save_writes_again(client, monkeypatch):
    monkeypatch.setattr(faults, "save_error", lambda request: "ERR 0x99: Save failed. Try again.")
    start(client, "address")
    stage(client, "address", **ADDRESS)
    page = client.post(f"/policy/{PID}/save")
    assert "ERR 0x99" in page.text and "Endorsement Saved" not in page.text
    assert len(query(client, "SELECT * FROM endorsements")) == 1
    client.post(f"/policy/{PID}/save")
    assert len(query(client, "SELECT * FROM endorsements")) == 2
