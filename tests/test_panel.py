import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from panel import app as panel_app
from panel import db, faults, rating

PID = "LSM-2048813"
TERM_DAYS = 181  # 2026-09-01 to 2027-03-01
BILL_OF_SALE = {"vh_bos": ("bos.pdf", b"%PDF-1.4 bill of sale", "application/pdf")}


@pytest.fixture
def client(tmp_path, monkeypatch):
    path = tmp_path / "panel.db"
    monkeypatch.setenv("PANEL_DB", str(path))
    monkeypatch.setenv("PANEL_TODAY", "2026-12-14")
    db.reset(path)
    conn = sqlite3.connect(path)
    with conn:
        conn.execute("UPDATE policies SET term_start = '2026-09-01', term_end = '2027-03-01' WHERE id = ?", (PID,))
        conn.execute("DELETE FROM endorsements WHERE policy_id = ?", (PID,))
    conn.close()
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


def endorsements(client):
    return query(client, "SELECT * FROM endorsements WHERE policy_id = ? ORDER BY id", PID)


def policy(client):
    return query(client, "SELECT * FROM policies WHERE id = ?", PID)[0]


def snapshot(client):
    return (policy(client), query(client, "SELECT * FROM drivers WHERE policy_id = ? ORDER BY id", PID),
            query(client, "SELECT * FROM vehicles WHERE policy_id = ? ORDER BY id", PID))


def audit_tables(client):
    return [r["table_name"] for r in query(client, "SELECT table_name FROM audit_log ORDER BY id")]


def driver_id(client, relation):
    return query(client, "SELECT id FROM drivers WHERE relation = ? AND policy_id = ?", relation, PID)[0]["id"]


def vehicle_id(client):
    return query(client, "SELECT id FROM vehicles WHERE policy_id = ? ORDER BY id", PID)[0]["id"]


def start(client, effective="2026-12-20", code="", tab="summary"):
    return client.post(f"/policy/{PID}/start", data={"tab": tab, "pc_eff": effective, "pc_apv": code, "pc_dsc": ""})


def stage(client, kind, files=None, **data):
    return client.post(f"/policy/{PID}/stage/{kind}", data=data, files=files)


def bind(client):
    return client.post(f"/policy/{PID}/bind")


ADDRESS = {"ga_s1": "1 Main St", "ga_c2": "Georgetown", "ga_st3": "TX", "ga_z4": "78628"}
HOUSTON = {"ga_s1": "900 Bagby St", "ga_c2": "Houston", "ga_st3": "TX", "ga_z4": "77002"}
MAILING = {"ml_s1": "PO Box 77", "ml_c2": "Round Rock", "ml_st3": "TX", "ml_z4": "78680"}
DRIVER = {"dr_fn": "Kid", "dr_ln": "Whitcombe", "dr_sx": "", "dr_dob": "2006-01-01", "dr_lic": "999", "dr_ls": "TX",
          "dr_rel": "child"}


def stage_replace(client, year="2025", make="Tesla", model="Model 3", files=BILL_OF_SALE):
    return stage(client, "replace_vehicle", files=files, target_id=str(vehicle_id(client)), vh_vin="5YJ3E1EA7NF000001",
                 vh_yr=year, vh_mk=make, vh_md=model)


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


def test_job_screens_show_the_stable_labels(client):
    assert 'value="Start Policy Change"' in client.get(f"/policy/{PID}").text
    form = client.get(f"/policy/{PID}/start").text
    for label in ("Effective Date", "Approval Code", "Description"):
        assert f">{label}</label>" in form
    assert 'value="Continue"' in form
    start(client)
    address = client.get(f"/policy/{PID}?tab=address").text
    assert address.count(">Street</label>") == 2 and "<h4>Mailing Address</h4>" in address
    assert 'value="Update Address"' in address and 'value="Update Mailing Address"' in address
    drivers = client.get(f"/policy/{PID}?tab=drivers").text
    assert ">Suffix</label>" in drivers and 'value="Remove"' in drivers and 'value="Correct Name"' in drivers
    assert 'value="Add Driver"' in drivers
    assert 'value="Replace"' in client.get(f"/policy/{PID}?tab=vehicles").text
    replace = client.post(f"/policy/{PID}/vehicle/{vehicle_id(client)}/replace").text
    assert ">Bill of Sale</label>" in replace and 'type="file"' in replace and ">New VIN</label>" in replace
    stage(client, "address", **ADDRESS)
    quote = client.get(f"/policy/{PID}/quote").text
    assert "Premium Change (prorated)" in quote
    for button in ("Bind &amp; Issue", "Add Another Change", "Cancel Policy Change"):
        assert f'value="{button}"' in quote


def test_address_flow(client):
    start(client)
    page = stage(client, "address", **ADDRESS)
    assert "1 change(s) staged" in page.text and "1 Main St" in page.text
    assert "1 Main St" in client.get(f"/policy/{PID}/quote").text
    done = bind(client)
    assert "<h3>Policy Change (Bound)</h3>" in done.text
    [end] = endorsements(client)
    assert end["id"] in done.text
    assert (end["type"], end["status"], end["is_rating"], end["effective_date"]) == ("address", "bound", 1, "2026-12-20")
    assert end["premium_before"] == end["premium_after"] and end["prorated_delta_cents"] == 0
    assert policy(client)["garaging_street"] == "1 Main St"
    assert audit_tables(client) == ["policies", "endorsements"]
    assert {r["session_id"] for r in query(client, "SELECT session_id FROM audit_log")} == {client.cookies.get("PDSESSID")}
    assert end["id"] in client.get(f"/policy/{PID}?tab=history").text


def stage_houston(client):
    stage(client, "address", **HOUSTON)


def stage_young_driver(client):
    stage(client, "add_driver", **DRIVER)


def stage_remove_spouse(client):
    stage(client, "remove_driver", target_id=str(driver_id(client, "spouse")))


@pytest.mark.parametrize("kind,staging,tables", [
    ("address", stage_houston, ["endorsements", "policies"]),
    ("add_driver", stage_young_driver, ["drivers", "endorsements", "policies"]),
    ("remove_driver", stage_remove_spouse, ["drivers", "endorsements"]),
    ("replace_vehicle", stage_replace, ["endorsements", "policies", "vehicles", "vehicles"]),
])
def test_rating_change_rerates_with_prorated_delta(client, kind, staging, tables):
    old_policy, drivers, vehicles = snapshot(client)
    start(client)
    staging(client)
    quote = client.get(f"/policy/{PID}/quote").text
    bind(client)
    [end] = endorsements(client)
    new_policy, new_drivers, new_vehicles = snapshot(client)
    before = old_policy["premium_cents"]
    want = round(before * rating.rate(new_policy, new_drivers, new_vehicles) / rating.rate(old_policy, drivers, vehicles))
    assert (end["type"], end["status"], end["is_rating"]) == (kind, "bound", 1)
    assert (end["premium_before"], end["premium_after"], new_policy["premium_cents"]) == (before, want, want)
    assert end["prorated_delta_cents"] == round((want - before) * 71 / TERM_DAYS)
    assert panel_app.signed(end["prorated_delta_cents"]) in quote
    if kind != "remove_driver":
        assert want > before and end["prorated_delta_cents"] > 0
    assert sorted(audit_tables(client)) == tables


def test_add_driver_keeps_suffix(client):
    start(client)
    stage(client, "add_driver", **{**DRIVER, "dr_fn": "Robert", "dr_sx": "Jr.", "dr_dob": "1990-02-02"})
    bind(client)
    [added] = query(client, "SELECT * FROM drivers WHERE policy_id = ? AND first = 'Robert'", PID)
    assert added["suffix"] == "Jr."
    drv = [r for r in query(client, "SELECT * FROM audit_log") if r["table_name"] == "drivers"][0]
    assert json.loads(drv["after_json"])["policy_id"] == PID


def test_combined_job_is_rating(client):
    start(client)
    stage(client, "address", **HOUSTON)
    stage(client, "mailing_address", **MAILING)
    stage(client, "add_driver", **DRIVER)
    bind(client)
    [end] = endorsements(client)
    assert end["type"] == "combined" and end["is_rating"] == 1 and end["premium_after"] > end["premium_before"]
    assert policy(client)["mailing_street"] == "PO Box 77"
    assert sorted(audit_tables(client)) == ["drivers", "endorsements", "policies"]


def test_mailing_address_is_non_rating(client):
    before = policy(client)
    start(client)
    stage(client, "mailing_address", **MAILING)
    assert "Non-rating change" in client.get(f"/policy/{PID}/quote").text
    assert "Policy Change (Bound)" in bind(client).text
    [end] = endorsements(client)
    assert (end["type"], end["is_rating"], end["prorated_delta_cents"]) == ("mailing_address", 0, 0)
    assert end["premium_before"] == end["premium_after"] == before["premium_cents"]
    after = policy(client)
    assert (after["mailing_street"], after["mailing_zip"]) == ("PO Box 77", "78680")
    assert after["garaging_street"] == before["garaging_street"] and after["premium_cents"] == before["premium_cents"]
    assert audit_tables(client) == ["policies", "endorsements"]


def test_name_correction_is_non_rating_and_only_touches_the_driver(client):
    before = policy(client)
    self_id = driver_id(client, "self")
    start(client)
    form = client.post(f"/policy/{PID}/driver/{self_id}/correct").text
    assert 'value="Update Name"' in form
    stage(client, "name_correction", target_id=str(self_id), nc_fn="Dana", nc_ln="Whitcombe", nc_sx="Sr.")
    bind(client)
    [end] = endorsements(client)
    assert (end["type"], end["is_rating"], end["prorated_delta_cents"]) == ("name_correction", 0, 0)
    assert end["premium_after"] == before["premium_cents"]
    [row] = query(client, "SELECT * FROM drivers WHERE id = ?", self_id)
    assert (row["first"], row["last"], row["suffix"]) == ("Dana", "Whitcombe", "Sr.")
    assert policy(client) == before
    assert audit_tables(client) == ["drivers", "endorsements"]
    update = query(client, "SELECT * FROM audit_log WHERE table_name = 'drivers'")[0]
    assert update["action"] == "update" and json.loads(update["after_json"])["policy_id"] == PID


def test_effective_date_window(client):
    page = start(client, "2027-01-14")
    assert "ERR 0x31: Effective date more than 30 days in the future" in page.text
    assert "Policy Change in progress" not in client.get(f"/policy/{PID}").text
    assert "Policy Change in progress" in start(client, "2027-01-13").text


def test_backdating_needs_an_approval_code(client):
    for code in ("", "UW-1234", "uw-12345"):
        assert "ERR 0x32: Backdated change requires an approval code" in start(client, "2026-12-10", code).text
    assert "Policy Change in progress" in start(client, "2026-12-10", "UW-12345").text
    stage(client, "address", **HOUSTON)
    assert "UW-12345" in client.get(f"/policy/{PID}/quote").text
    assert "Policy Change (Bound)" in bind(client).text
    [end] = endorsements(client)
    assert end["effective_date"] == "2026-12-10"
    assert end["prorated_delta_cents"] == round((end["premium_after"] - end["premium_before"]) * 81 / TERM_DAYS)


def test_panel_today_is_honoured(client, monkeypatch):
    monkeypatch.setenv("PANEL_TODAY", "2027-01-10")
    assert "ERR 0x32" in start(client, "2026-12-20").text
    monkeypatch.setenv("PANEL_TODAY", "2026-12-01")
    assert "ERR 0x31" in start(client, "2027-01-05").text
    monkeypatch.setenv("PANEL_TODAY", "2026-12-14")
    assert "Policy Change in progress" in start(client, "2027-01-05").text


def test_term_comes_from_the_policy_or_six_months_from_its_effective_date(client):
    conn = sqlite3.connect(client.path)
    with conn:
        conn.execute("UPDATE policies SET term_start = '', term_end = '' WHERE id = ?", (PID,))
    start(client)
    stage(client, "address", **HOUSTON)
    assert "2026-09-01 to 2027-03-01 &middot; 71 of 181 days remaining" in client.get(f"/policy/{PID}/quote").text
    with conn:
        conn.execute("UPDATE policies SET term_start = '2026-10-15', term_end = '2027-04-15' WHERE id = ?", (PID,))
    conn.close()
    assert "116 of 182 days remaining" in client.get(f"/policy/{PID}/quote").text
    bind(client)
    [end] = endorsements(client)
    assert end["prorated_delta_cents"] == round((end["premium_after"] - end["premium_before"]) * 116 / 182)


def assert_pending_uw_and_nothing_else(client, page, before):
    assert "<h3>Policy Change (Pending UW Decision)</h3>" in page.text
    [end] = endorsements(client)
    assert end["id"] in page.text
    assert end["status"] == "pending_uw" and end["prorated_delta_cents"] == 0
    assert end["premium_after"] == end["premium_before"] == before[0]["premium_cents"]
    assert snapshot(client) == before
    assert audit_tables(client) == ["endorsements"]


@pytest.mark.parametrize("year,make,model", [("2027", "Porsche", "Cayenne"), ("2026", "Land Rover", "Defender")])
def test_expensive_vehicle_is_referred_to_underwriting(client, year, make, model):
    assert rating.vehicle_value(int(year), make, model) > panel_app.UW_VEHICLE_LIMIT
    before = snapshot(client)
    start(client)
    stage_replace(client, year, make, model)
    assert "UW REFERRAL" in client.get(f"/policy/{PID}/quote").text
    assert_pending_uw_and_nothing_else(client, bind(client), before)


def test_driver_under_18_is_referred_to_underwriting(client):
    before = snapshot(client)
    start(client)
    stage(client, "add_driver", **{**DRIVER, "dr_dob": "2009-06-01"})
    assert_pending_uw_and_nothing_else(client, bind(client), before)


def test_replace_vehicle_needs_a_bill_of_sale(client):
    before = snapshot(client)
    start(client)
    for files in (None, {"vh_bos": ("empty.pdf", b"", "application/pdf")}):
        stage_replace(client, files=files)
        assert "MISSING" in client.get(f"/policy/{PID}/quote").text
        page = bind(client)
        assert "ERR 0x41: Required document missing: bill of sale" in page.text
        assert "Policy Change Quote" in page.text
        assert not endorsements(client) and snapshot(client) == before
    stage_replace(client)
    assert "Received: bos.pdf" in client.get(f"/policy/{PID}/quote").text
    assert "Policy Change (Bound)" in bind(client).text
    [end] = endorsements(client)
    stored = client.path.parent / "documents" / f"{end['id']}-bos.pdf"
    assert stored.read_bytes() == BILL_OF_SALE["vh_bos"][1]


def test_out_of_sequence_change_needs_resolve_and_rerates_the_later_endorsement(client):
    start(client, "2026-12-28")
    stage(client, "add_driver", **DRIVER)
    bind(client)
    [later] = endorsements(client)

    start(client, "2026-12-20")
    stage(client, "address", **HOUSTON)
    page = bind(client)
    assert "<h3>Out-of-Sequence Conflict</h3>" in page.text and later["id"] in page.text
    assert 'value="Resolve"' in page.text
    assert len(endorsements(client)) == 1 and policy(client)["garaging_zip"] != "77002"

    done = client.post(f"/policy/{PID}/resolve")
    assert "Policy Change (Bound)" in done.text
    rerated, new = endorsements(client)
    assert rerated["id"] == later["id"] and new["effective_date"] == "2026-12-20"
    assert new["premium_before"] == later["premium_after"]
    assert rerated["premium_before"] > later["premium_before"] and rerated["premium_after"] > later["premium_after"]
    assert rerated["premium_after"] == new["premium_after"] == policy(client)["premium_cents"]
    assert rerated["prorated_delta_cents"] == round(
        (rerated["premium_after"] - rerated["premium_before"]) * 63 / TERM_DAYS)
    update = query(client, "SELECT * FROM audit_log WHERE table_name = 'endorsements' AND action = 'update'")
    assert [u["row_id"] for u in update] == [later["id"]]
    assert json.loads(update[0]["before_json"]) == later
    assert json.loads(update[0]["after_json"])["policy_id"] == PID


def test_same_day_change_is_not_out_of_sequence(client):
    for _ in range(2):
        start(client)
        stage(client, "add_driver", **DRIVER)
        assert "Policy Change (Bound)" in bind(client).text
    assert len(endorsements(client)) == 2


def test_fake_bind_shows_bound_but_writes_nothing(client, monkeypatch):
    monkeypatch.setattr(faults, "bind_is_fake", lambda request: True)
    before = snapshot(client)
    start(client)
    stage(client, "address", **HOUSTON)
    page = bind(client)
    assert "<h3>Policy Change (Bound)</h3>" in page.text and "END-" in page.text
    assert not endorsements(client) and not audit_tables(client) and snapshot(client) == before
    assert "Policy Change in progress" not in client.get(f"/policy/{PID}").text


def test_save_error_keeps_the_job_and_a_second_bind_writes_again(client, monkeypatch):
    monkeypatch.setattr(faults, "save_error", lambda request: "ERR 0x99: Save failed. Try again.")
    start(client)
    stage(client, "address", **ADDRESS)
    page = bind(client)
    assert "ERR 0x99" in page.text and "Policy Change Quote" in page.text and "Policy Change (Bound)" not in page.text
    assert len(endorsements(client)) == 1
    bind(client)
    assert len(endorsements(client)) == 2


@pytest.mark.parametrize("kind,data,err", [
    ("address", {**ADDRESS, "ga_st3": "Texas"}, "ERR 0x1A"),
    ("address", {**ADDRESS, "ga_z4": "786"}, "ERR 0x1B"),
    ("address", {**ADDRESS, "ga_c2": ""}, "ERR 0x0E"),
    ("mailing_address", {**MAILING, "ml_z4": "7868"}, "ERR 0x1B"),
    ("add_driver", {**DRIVER, "dr_dob": "1/1/2008"}, "ERR 0x1C"),
    ("add_driver", {**DRIVER, "dr_ln": ""}, "ERR 0x0E"),
])
def test_validation_errors(client, kind, data, err):
    start(client)
    page = stage(client, kind, **data)
    assert err in page.text and "0 change(s) staged" in page.text
    bind(client)
    assert not endorsements(client)


def test_start_needs_an_iso_effective_date(client):
    assert "ERR 0x1C" in start(client, "12/20/2026").text
    assert "ERR 0x0E" in start(client, "").text


def test_vin_must_be_17_chars(client):
    start(client)
    page = stage(client, "replace_vehicle", target_id=str(vehicle_id(client)), vh_vin="SHORT", vh_yr="2025",
                 vh_mk="Honda", vh_md="Civic")
    assert "ERR 0x1D" in page.text and 'value="Replace Vehicle"' in page.text


def test_staging_needs_a_job(client):
    page = stage(client, "address", **ADDRESS)
    assert page.url.path == f"/policy/{PID}" and 'value="Start Policy Change"' in page.text
    bind(client)
    assert not endorsements(client)


def test_cancel_drops_the_job(client):
    start(client)
    stage(client, "address", **ADDRESS)
    client.post(f"/policy/{PID}/cancel")
    bind(client)
    assert not endorsements(client)


def test_job_dies_with_the_session(client):
    start(client)
    stage(client, "address", **ADDRESS)
    client.get("/logout")
    client.post("/login", data={"lgn_u": "agent", "lgn_p": "pw"})
    bind(client)
    assert not endorsements(client)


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
    assert rating.vehicle_value(2027, "Porsche", "Cayenne") == 9_000_000
    assert rating.vehicle_value(2026, "Land Rover", "Defender") == 8_400_000
