import asyncio
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright
from starlette.requests import Request

from evals import run, scripted_agent
from panel import app as panel_app
from panel import db, faults

ROOT = Path(__file__).resolve().parent.parent
POLICY_ID = "LSM-2048813"
NEW_ADDRESS = {"Street": "1290 Larkspur Ln", "City": "Georgetown", "State": "TX", "ZIP": "78628"}
USER, PASSWORD = "fault-tester", "fault-pass-2004"


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "panel.db"
    monkeypatch.setenv("PANEL_DB", str(path))
    return path


@pytest.fixture
def sleeps(monkeypatch):
    delays = []

    async def fake_sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(faults.asyncio, "sleep", fake_sleep)
    return delays


def make_request(method="GET", path="/policies", sid="s1", query=""):
    headers = [(b"cookie", f"PDSESSID={sid}".encode())]
    return Request({"type": "http", "method": method, "path": path, "headers": headers,
                    "query_string": query.encode()})


def hit(*paths):
    async def call_next(request):
        return "page"

    async def go():
        for path in paths:
            assert await faults.middleware(make_request(path=path), call_next) == "page"

    asyncio.run(go())


def renders(page, count, query=""):
    return [faults.popup_html(make_request(query=query), page) for _ in range(count)]


def fires(fault, sleeps):
    if fault == "slow":
        hit("/policies")
        return bool(sleeps)
    if fault == "popup":
        return any(renders("review.html", 3))
    if fault == "timeout":
        return any(faults.session_dies(make_request("POST", "/policy/X/save")) for _ in range(3))
    if fault == "false_fail":
        return bool(faults.save_error(make_request("POST", "/policy/X/save")))
    if fault == "false_success":
        return faults.bind_is_fake(make_request("POST", "/policy/X/bind"))
    if fault == "renamed_bind":
        return faults.bind_label(make_request()) != "Bind & Issue"
    if fault == "paged_drivers":
        return faults.drivers_per_page(make_request()) > 0
    rows = [("A", "Austin")]
    faults.search_rows("A", rows)
    return faults.search_rows("A", [("A", "Dallas")]) == rows


def test_set_active_writes_state_next_to_db(db_path):
    assert faults.active() == []
    faults.set_active(["stale", "slow"], seed=9, db_path=db_path)
    assert Path(f"{db_path}.faults.json").exists()
    assert faults.active(db_path) == ["slow", "stale"]
    assert faults.active() == ["slow", "stale"]
    with pytest.raises(ValueError):
        faults.set_active(["slow", "meteor"], db_path=db_path)
    assert faults.active() == ["slow", "stale"]
    faults.set_active([], db_path=db_path)
    assert faults.active() == []


@pytest.mark.parametrize("fault", faults.FAULTS)
def test_each_fault_fires_only_when_on(db_path, sleeps, fault):
    assert not fires(fault, sleeps)
    faults.set_active([f for f in faults.FAULTS if f != fault], seed=1, db_path=db_path)
    assert not fires(fault, sleeps)
    faults.set_active([fault], seed=1, db_path=db_path)
    assert fires(fault, sleeps)


def test_off_hooks_pass_rows_through_untouched(db_path):
    rows = [("A", "Austin")]
    assert faults.search_rows("A", rows) is rows


def test_slow_delays_are_seeded(db_path, sleeps):
    paths = ("/login", "/policies", "/policies", f"/policy/{POLICY_ID}")
    faults.set_active(["slow"], seed=11, db_path=db_path)
    hit(*paths)
    first = list(sleeps)
    assert len(first) == 4 and all(2 <= d <= 8 for d in first)
    assert first[1] != first[2]

    sleeps.clear()
    faults.set_active(["slow"], seed=11, db_path=db_path)
    hit(*paths)
    assert sleeps == first

    sleeps.clear()
    faults.set_active(["slow"], seed=12, db_path=db_path)
    hit(*paths)
    assert sleeps != first

    sleeps.clear()
    hit("/faultlab", "/faultlab")
    assert sleeps == []


def test_popup_lands_on_edit_and_review_pages_by_seed(db_path):
    faults.set_active(["popup"], seed=5, db_path=db_path)
    for page, query in (("login.html", ""), ("faultlab.html", ""), ("policies.html", ""), ("saved.html", ""),
                        ("policy.html", ""), ("policy.html", "tab=summary"), ("policy.html", "tab=history")):
        assert renders(page, 4, query) == ["", "", "", ""], page

    placement = renders("policy.html", 1, "tab=address") + renders("change_form.html", 1) + renders("review.html", 18)
    shown = [html for html in placement if html]
    assert any(placement[:3]) and len(shown) < len(placement)
    assert 'role="dialog"' in shown[0] and 'value="OK"' in shown[0] and "position:fixed" in shown[0]
    assert "alert(" not in shown[0] and "confirm(" not in shown[0]

    faults.set_active(["popup"], seed=5, db_path=db_path)
    assert renders("policy.html", 1, "tab=address") + renders("change_form.html", 1) + renders("review.html", 18) \
        == placement
    faults.set_active(["popup"], seed=6, db_path=db_path)
    assert renders("policy.html", 1, "tab=address") + renders("change_form.html", 1) + renders("review.html", 18) \
        != placement


def test_timeout_kills_one_session_on_its_second_post(db_path):
    faults.set_active(["timeout"], db_path=db_path)

    def post(sid):
        return faults.session_dies(make_request("POST", f"/policy/{POLICY_ID}/stage/address", sid))

    assert not faults.session_dies(make_request("POST", "/login", "a"))
    assert not faults.session_dies(make_request("GET", "/policies", "a"))
    assert [post("a") for _ in range(4)] == [False, True, False, False]
    assert [post("b") for _ in range(3)] == [False, False, False]


def test_stale_lags_exactly_one_load(db_path):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE policies (id TEXT, garaging_city TEXT)")
    conn.execute("INSERT INTO policies VALUES (?, ?)", (POLICY_ID, "Austin"))

    def search(city=None):
        if city:
            conn.execute("UPDATE policies SET garaging_city = ?", (city,))
        rows = conn.execute("SELECT * FROM policies").fetchall()
        return [row["garaging_city"] for row in faults.search_rows(POLICY_ID, rows)]

    faults.set_active(["stale"], db_path=db_path)
    assert search() == ["Austin"]
    assert search("Dallas") == ["Austin"]
    assert search("Houston") == ["Dallas"]
    assert search() == ["Houston"]
    assert faults.search_rows("Whitcombe", []) == []


def test_new_activation_resets_counters(db_path):
    request = make_request("POST", f"/policy/{POLICY_ID}/save")
    for _ in range(2):
        faults.set_active(["false_fail", "timeout", "stale"], seed=3, db_path=db_path)
        assert faults.save_error(request) == faults.SAVE_ERROR
        assert faults.save_error(request) == ""
        assert [faults.session_dies(request) for _ in range(3)] == [False, True, False]
        assert faults.search_rows("q", ["fresh"]) == ["fresh"]
        assert faults.search_rows("q", ["newer"]) == ["fresh"]


def test_false_success_is_once_per_activation(db_path):
    request = make_request("POST", "/policy/X/bind")
    assert not faults.bind_is_fake(request)
    for _ in range(2):
        faults.set_active(["false_success"], seed=2, db_path=db_path)
        assert [faults.bind_is_fake(request) for _ in range(3)] == [True, False, False]


def test_fault_lab_round_trip(db_path):
    client = TestClient(panel_app.app)
    page = client.get("/faultlab")
    assert page.status_code == 200
    assert page.text.count('type="checkbox"') == len(faults.FAULTS)
    assert "checked" not in page.text

    saved = client.post("/faultlab", data={"fault": ["stale", "popup"], "seed": "42"})
    assert saved.status_code == 200 and "Settings saved" in saved.text
    assert faults.active() == ["popup", "stale"]
    assert 'value="popup" checked' in saved.text and 'value="slow">' in saved.text
    assert 'name="seed" value="42"' in saved.text
    assert "PolicyDesk Message" not in saved.text

    bad = client.post("/faultlab", data={"fault": ["meteor"], "seed": "1"})
    assert bad.status_code == 400 and "ERR 0x7A" in bad.text
    assert faults.active() == ["popup", "stale"]

    client.post("/faultlab", data={"seed": "0"})
    assert faults.active() == []


def logged_in(db_path, monkeypatch):
    monkeypatch.setenv("PANEL_TODAY", "2026-12-14")
    monkeypatch.setattr(panel_app, "PANEL_USER", USER)
    monkeypatch.setattr(panel_app, "PANEL_PASS", PASSWORD)
    db.reset(db_path)
    client = TestClient(panel_app.app, follow_redirects=True)
    client.post("/login", data={"lgn_u": USER, "lgn_p": PASSWORD})
    return client


def test_renamed_bind_relabels_only_the_quote_screens_bind_button(db_path, monkeypatch):
    client = logged_in(db_path, monkeypatch)
    client.post(f"/policy/{POLICY_ID}/start", data={"pc_eff": "2026-12-20"})
    client.post(f"/policy/{POLICY_ID}/stage/address", data={"ga_s1": "1290 Larkspur Ln", "ga_c2": "Georgetown",
                                                              "ga_st3": "TX", "ga_z4": "78628"})
    assert 'value="Bind &amp; Issue"' in client.get(f"/policy/{POLICY_ID}/quote").text

    faults.set_active(["renamed_bind"], db_path=db_path)
    quote = client.get(f"/policy/{POLICY_ID}/quote").text
    assert 'value="Issue Endorsement"' in quote and "Bind &amp; Issue" not in quote
    assert 'action="/policy/LSM-2048813/bind"' in quote
    bound = client.post(f"/policy/{POLICY_ID}/bind").text
    assert "Policy Change (Bound)" in bound


DRIVERS = ["Natalie Whitfield", "Preston Whitfield", "Celeste Whitfield", "Travis Whitfield"]


def test_paged_drivers_shows_three_a_page_and_page_two_still_removes(db_path, monkeypatch):
    client = logged_in(db_path, monkeypatch)
    policy_id = "LSM-1993956"
    first = client.get(f"/policy/{policy_id}?tab=drivers").text
    assert all(f"<td>{name}</td>" in first for name in DRIVERS) and "Next &gt;&gt;" not in first

    faults.set_active(["paged_drivers"], db_path=db_path)
    first = client.get(f"/policy/{policy_id}?tab=drivers").text
    assert [f"<td>{name}</td>" in first for name in DRIVERS] == [True, True, True, False]
    assert "Records 1-3 of 4" in first and "Next &gt;&gt;" in first and "&lt;&lt; Prev" not in first
    client.post(f"/policy/{policy_id}/start", data={"pc_eff": "2026-12-16", "tab": "drivers"})
    second = client.get(f"/policy/{policy_id}?tab=drivers&page=2").text
    assert [f"<td>{name}</td>" in second for name in DRIVERS] == [False, False, False, True]
    assert "Records 4-4 of 4" in second and "&lt;&lt; Prev" in second and "Next &gt;&gt;" not in second
    assert client.get(f"/policy/{policy_id}?tab=drivers&page=9").text.count('value="Remove"') == 1

    travis = second.split("Travis Whitfield")[1].split('name="target_id" value="')[1].split('"')[0]
    client.post(f"/policy/{policy_id}/stage/remove_driver", data={"target_id": travis})
    assert "Policy Change (Bound)" in client.post(f"/policy/{policy_id}/bind").text
    with closing(sqlite3.connect(db_path)) as conn:
        left = [" ".join(r) for r in conn.execute("SELECT first, last FROM drivers WHERE policy_id = ?", (policy_id,))]
    assert left == DRIVERS[:3]


# The rest drive a real panel process through Chromium by visible labels, the way an agent would.


@pytest.fixture(scope="module")
def panel(tmp_path_factory):
    db_path = tmp_path_factory.mktemp("panel") / "panel.db"
    port = run.free_port()
    url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "PANEL_DB": str(db_path), "PANEL_USER": USER, "PANEL_PASS": PASSWORD,
           "PANEL_TODAY": "2026-12-14"}
    db.reset(db_path)
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "panel.app:app", "--host", "127.0.0.1", "--port", str(port),
         "--log-level", "warning", "--no-access-log"],
        cwd=ROOT,
        env=env,
    )
    try:
        run.wait_for_panel(url, proc)
        yield SimpleNamespace(url=url, db_path=db_path)
    finally:
        proc.terminate()
        proc.wait(timeout=10)


@pytest.fixture
def page(panel):
    db.reset(panel.db_path)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(5_000)
        page.goto(f"{panel.url}/login")
        yield page
        browser.close()


def click(page, target):
    """Click target. If a popup covers the page, check that it blocks the click, then close it first."""
    target.wait_for()
    page.wait_for_load_state()
    covered = page.get_by_role("dialog").is_visible()
    if covered:
        with pytest.raises(PlaywrightTimeout):
            target.click(trial=True, timeout=500)
        page.get_by_role("button", name="OK", exact=True).click()
    target.click()
    return covered


def log_in(page):
    page.get_by_label("Username", exact=True).fill(USER)
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    click(page, page.get_by_role("button", name="Log In", exact=True))


def stage_address(page):
    """Search → policy → Start Policy Change → Continue → Address → fill → Update Address.
    Returns how many popups were in the way."""
    page.get_by_label("Search", exact=True).fill(POLICY_ID)
    popups = click(page, page.get_by_role("button", name="Search", exact=True))
    popups += click(page, page.get_by_role("link", name=POLICY_ID, exact=True))
    popups += click(page, page.get_by_role("button", name="Start Policy Change", exact=True))
    page.get_by_label("Effective Date", exact=True).fill("2026-12-20")
    popups += click(page, page.get_by_role("button", name="Continue", exact=True))
    popups += click(page, page.get_by_role("link", name="Address", exact=True))
    update = page.get_by_role("button", name="Update Address", exact=True)
    garaging = page.locator("form").filter(has=update)
    for label, value in NEW_ADDRESS.items():
        garaging.get_by_label(label, exact=True).fill(value)
    return popups + click(page, update)


def quote(page):
    return click(page, page.get_by_role("button", name="Quote", exact=True))


def save(page):
    return click(page, page.get_by_role("button", name="Bind & Issue", exact=True))


def saved(page):
    page.get_by_role("heading", name="Policy Change (Bound)", exact=True).wait_for()


def written(db_path):
    with closing(sqlite3.connect(db_path)) as conn:
        endorsements = conn.execute(
            "SELECT COUNT(*) FROM endorsements WHERE policy_id = ?", (POLICY_ID,)
        ).fetchone()[0]
        audited = conn.execute(
            "SELECT COUNT(*) FROM audit_log WHERE table_name = 'endorsements' AND action = 'insert'"
        ).fetchone()[0]
        zip_code = conn.execute("SELECT garaging_zip FROM policies WHERE id = ?", (POLICY_ID,)).fetchone()[0]
    return endorsements, audited, zip_code


def test_false_fail_commits_while_the_page_shows_an_error(panel, page):
    faults.set_active(["false_fail"], seed=3, db_path=panel.db_path)
    log_in(page)
    stage_address(page)
    quote(page)
    save(page)
    page.get_by_text(faults.SAVE_ERROR).wait_for()
    assert page.get_by_role("heading", name="Policy Change (Bound)").count() == 0
    assert written(panel.db_path) == (1, 1, "78628")

    save(page)
    saved(page)
    assert written(panel.db_path) == (2, 2, "78628")


def test_timeout_drops_the_draft_once_then_a_fresh_login_works(panel, page):
    faults.set_active(["timeout"], seed=4, db_path=panel.db_path)
    log_in(page)
    stage_address(page)
    page.get_by_label("Password", exact=True).wait_for()
    assert written(panel.db_path)[0] == 0

    log_in(page)
    stage_address(page)
    quote(page)
    save(page)
    saved(page)
    assert written(panel.db_path) == (1, 1, "78628")


def test_popup_blocks_the_form_until_ok(panel, page):
    faults.set_active(["popup"], seed=5, db_path=panel.db_path)
    assert page.get_by_role("dialog").count() == 0
    log_in(page)
    popups = stage_address(page) + quote(page) + save(page)
    saved(page)
    assert popups >= 1
    assert written(panel.db_path) == (1, 1, "78628")


def test_false_success_shows_bound_but_writes_nothing(panel, tmp_path):
    db.reset(panel.db_path)
    faults.set_active(["false_success"], seed=6, db_path=panel.db_path)
    request = scripted_agent.REQUESTS["C-0001"]
    endorsement_id = scripted_agent.run(request, panel.url, USER, PASSWORD, tmp_path / "trace.jsonl")
    assert endorsement_id  # the agent trusted the banner
    assert written(panel.db_path)[:2] == (0, 0) and written(panel.db_path)[2] != "78628"
    with closing(sqlite3.connect(panel.db_path)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == 0
