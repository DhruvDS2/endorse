"""Tests for the agent/ fixes in patches/. agent/ is Dhruv's to edit, so the fixes ship as patches: each patch removes
the xfail markers on its own tests, and applying patches/01..07 in order turns every test here into a plain pass.

No model is called: the LLM is a fake that returns fixed tool calls, and the Judge's read-back is monkeypatched.
The requests mirror what intake produced for the Dec 21 headline eval (results/20261221-180715-719448.json)."""
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from playwright.sync_api import sync_playwright

from agent import loop, planner, recover, verify
from agent.judge import Judge
from agent.models import Call, Claude
from agent.reader import Plan, Reader
from agent.writer import Writer
from contracts.agent import Panel
from contracts.change_request import ChangeRequest
from evals import run
from panel import db

ROOT = Path(__file__).resolve().parent.parent
PANEL = Panel(base_url="http://panel.test", user="agent", password="pw")
PROCEED = {"action": "proceed", "reason": "the SOPs allow it", "sop_rules": [], "sections": []}


class FakeLLM:
    model = "fake-model"

    def __init__(self, *calls):
        self.calls = list(calls)
        self.seen = []

    def complete(self, system, messages, tools, max_tokens=1024):
        self.seen.append({"system": system, "messages": messages, "tools": tools, "max_tokens": max_tokens})
        return self.calls.pop(0) if self.calls else Call("decision", dict(PROCEED))


class FakeTrace:
    def __init__(self):
        self.events = []

    def log(self, kind, summary, output="", ok=True, model="", tokens=0, cost=0.0, rules=()):
        self.events.append({"kind": kind, "summary": summary, "output": str(output), "ok": ok})


class FakeClient:
    """Stands in for anthropic.Anthropic(): messages.create returns the queued responses in order."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


def response(stop_reason, *blocks, **usage):
    usage = {"input_tokens": 6000, "output_tokens": 600, **usage}
    return SimpleNamespace(content=list(blocks), stop_reason=stop_reason, usage=SimpleNamespace(**usage))


def tool_use(name, args):
    return SimpleNamespace(type="tool_use", name=name, input=args)


THINKING = SimpleNamespace(type="thinking", thinking="")


class StubPage:
    """Just enough of a Playwright page for Writer.write: one page of text, no controls, no popups."""

    url = "http://panel.test/policy/LSM-0000001?tab=summary"

    def __init__(self, text="Policy LSM-0000001 Summary"):
        self.text = text

    def inner_text(self, selector):
        return self.text

    def evaluate(self, script):
        return {"elements": [], "text": self.text}

    def locator(self, selector):
        return SimpleNamespace(count=lambda: 0)

    def get_by_role(self, *args, **kwargs):
        return SimpleNamespace(count=lambda: 0)

    def goto(self, url):
        pass

    def wait_for_load_state(self):
        pass


def snapshot(email, drivers=(), vehicles=(), endorsements=(), **policy):
    """A read_policy() result. Drivers are names (or dicts), vehicles are (year, make, model, vin)."""
    fields = {"id": "LSM-0000001", "insured_name": "", "insured_email": email, **dict.fromkeys(verify.POLICY_KEYS, ""),
              "garaging_street": "100 Main St", "garaging_city": "Tulsa", "garaging_state": "OK",
              "garaging_zip": "74103", **policy}
    rows = [d if isinstance(d, dict) else {"name": d, "dob": "1980-01-01", "license_no": f"D{i}00",
                                           "license_state": "OK", "relation": "self"}
            for i, d in enumerate(drivers)]
    return {"policy": fields, "drivers": rows,
            "vehicles": [dict(zip(("year", "make", "model", "vin"), v)) for v in vehicles],
            "endorsements": [dict(zip(("id", "type", "effective_date", "status"), e)) for e in endorsements]}


def request(case_id, email, changes, low=None, missing=(), effective="2026-12-20", **extra):
    """A ChangeRequest that's sure of everything except the paths in `low` ({path: confidence}) and `missing`."""
    confidence = {"policy_id": 1.0, "requester_email": 1.0, "effective_date": 1.0, **(low or {})}
    confidence.update(dict.fromkeys(missing, 0.0))
    return ChangeRequest.model_validate({"case_id": case_id, "policy_id": "LSM-0000001", "requester_email": email,
                                         "effective_date": effective, "changes": changes, "confidence": confidence,
                                         "missing": list(missing), **extra})


def remove(first, last):
    return {"type": "remove_driver", "first": first, "last": last, "reason": ""}


def add(first, last, dob="1990-01-01", license_no="L1234567", relation="other"):
    return {"type": "add_driver", "first": first, "last": last, "dob": dob, "license_no": license_no,
            "license_state": "OK", "relation": relation}


def replace(make, model, year=None, old_vin="", new=("1HGCV1F30NA071482", 2022, "Honda", "Accord")):
    return {"type": "replace_vehicle", "old_vin": old_vin, "old_year": year, "old_make": make, "old_model": model,
            "new_vin": new[0], "year": new[1], "make": new[2], "model": new[3], "has_lienholder": False}


def address(street="1640 Calle Ponderosa", city="Santa Fe", state="NM", zip_code="87505"):
    return {"type": "address", "street": street, "city": city, "state": state, "zip": zip_code}


BILL = {"bill_of_sale": "data/cases/C-0006/attachments/bill_of_sale_honda.png"}
WHITFIELDS = ["Natalie Whitfield", "Preston Whitfield", "Celeste Whitfield", "Travis Whitfield"]
DUNAWAYS = ["Terrence Dunaway", "Shelby Dunaway", "Neil Dunaway"]
VARNERS = ["Georgia Varner", "Preston Varner", "Dante Varner", "Brooke Varner"]
ALTIMA = ("2009", "Nissan", "Altima", "1N40GEARX9E620415")
SILVERADO = ("2008", "Chevrolet", "Silverado 1500", "1GC107ET28L034953")
MALIBUS = [("2017", "Chevrolet", "Malibu", "1G1PGKBMXHY066308"), ("2024", "Chevrolet", "Malibu", "1G1PL8TZ0RV609600")]

def c0003():
    email = "natalie_whitfield@homemail.example"
    return request("C-0003", email, [remove("Celeste", "")], missing=["changes.0.last"]), snapshot(email, WHITFIELDS)


def c0035():
    email = "terrence.dunaway@inbox.example"
    return (request("C-0035", email, [remove("Neil", "Dunaway")], low={"changes.0.last": 0.6}),
            snapshot(email, DUNAWAYS, [("2017", "Toyota", "Tacoma", "3TM5DS6SXHF415208")]))


def c0022(last=""):
    email = "colby.whitfield@homemail.example"
    changes = [remove("Natalie", last), add("Hector", "Lucero", "1998-08-03", "074529183")]
    return (request("C-0022", email, changes, missing=["changes.0.last"], effective="2026-12-12"),
            snapshot(email, ["Colby Whitfield", "Natalie Castellanos"]))


def c0034():
    email = "georgiavarner90@inbox.example"
    changes = [address("3012 Brushy Bend Dr", "Round Rock", "TX", "78681"), remove("Dante", "Varner"),
               replace("Chevrolet", "Malibu", 2017, new=("JM3KFBCM7S1402183", 2025, "Mazda", "CX-5"))]
    return (request("C-0034", email, changes, low={"changes.1.last": 0.65}, documents=BILL),
            snapshot(email, VARNERS, MALIBUS))


def c0006():
    email = "marcus.v6@inbox.example"
    return (request("C-0006", email, [replace("Nissan", "Altima")], low={"policy_id": 0.75},
                    missing=["changes.0.old_vin"], documents=BILL),
            snapshot(email, ["Marcus Vance"], [ALTIMA, SILVERADO]))


def c0027():
    email = "spencer.esparza@postbox.example"
    return (request("C-0027", email, [replace("Toyota", "Camry")], low={"changes.0.old_make": 0.8},
                    missing=["changes.0.old_vin"], documents=BILL),
            snapshot(email, ["Spencer Esparza"], [("2016", "Toyota", "Camry", "4T105TGM9GA707061"),
                                                  ("2023", "Toyota", "Tacoma", "3TMXXFR12PL329790")]))


def c0036():
    email = "spencer_cantu@inbox.example"
    new = ("1FTFW1E52MFB30917", 2021, "Ford", "F-150")
    return (request("C-0036", email, [replace("Subaru", "Forester", new=new)], missing=["changes.0.old_vin"],
                    effective="2026-12-17", documents=BILL),
            snapshot(email, ["Spencer Cantu"], [("2019", "Subaru", "Forester", "JF2ZHSYM2KR266008")]))


def c0005():
    email = "bquintero@inbox.example"
    return (request("C-0005", email, [add("Julian", "Batiste", "1986-02-19", "")], low={"policy_id": 0.7},
                    missing=["changes.0.license_no"]),
            snapshot(email, ["Brianna Quintero"], [("2019", "Nissan", "Frontier", "1N6ED1EK3KN600001")]))


def c0014(license_no=""):
    email = "darnellnavarro98@netmail.example"
    changes = [address(), add("Adriana", "Navarro", "1984-05-09", license_no, "spouse")]
    return (request("C-0014", email, changes, missing=["changes.1.license_no"], effective="2026-12-15"),
            snapshot(email, ["Darnell Navarro"], [("2019", "Nissan", "Frontier", "1N6AD0EV5KN700002")]))


def c0023():
    email = "noelle.ellsworth@inbox.example"
    changes = [replace("Toyota", "Highlander", 2014, new=("5TDKDRBH8RS052281", 2024, "Toyota", "Highlander")),
               add("Logan", "Pryor", "", "P718205364")]
    return (request("C-0023", email, changes, missing=["changes.1.dob"], documents=BILL),
            snapshot(email, ["Noelle Ellsworth", "Terrence Ellsworth"],
                     [("2014", "Toyota", "Highlander", "5TDRKM3H8EN600195"),
                      ("2025", "Hyundai", "Tucson", "KM8NU4574SB769756")]))


def c0024():
    email = "renfro.l@webmail.example"
    return (request("C-0024", email, [add("Wendy", "Haskins", "", "935118204")], missing=["changes.0.dob"]),
            snapshot(email, ["Landon Renfro"], [("2014", "Jeep", "Grand Cherokee", "1C4RJFAG5EC000003")]))


@pytest.fixture
def no_manual(monkeypatch):
    """planner.decide without loading the retrieval index."""
    monkeypatch.setattr(planner, "manual_sections", lambda request, before: [])


# ---------- 01 · find the vehicle when intake couldn't read its year ----------


@pytest.mark.xfail(strict=True, reason="needs patches/01-vehicle-without-year.patch")
def test_01_vehicle_without_a_year_matches_on_make_and_model():
    req, before = c0006()
    [found] = verify.find_vehicle(before["vehicles"], req.changes[0])
    assert found["vin"] == ALTIMA[3]


@pytest.mark.xfail(strict=True, reason="needs patches/01-vehicle-without-year.patch")
@pytest.mark.parametrize("case", [c0006, c0027, c0036])
def test_01_gate_lets_a_yearless_replacement_through(case):
    req, before = case()
    assert planner.gates(req, before).escalate == ""


def test_01_two_of_the_same_make_and_model_still_escalate():
    email = "georgiavarner90@inbox.example"
    req = request("C-0034", email, [replace("Chevrolet", "Malibu")], missing=["changes.0.old_vin"])
    gates = planner.gates(req, snapshot(email, VARNERS, MALIBUS))
    assert gates.rule == "target_not_found"


def test_01_a_year_still_has_to_match():
    req, before = c0006()
    req.changes[0].old_year = 2015
    assert verify.find_vehicle(before["vehicles"], req.changes[0]) == []


@pytest.mark.xfail(strict=True, reason="needs patches/01-vehicle-without-year.patch")
def test_01_judge_passes_a_correct_yearless_replacement(monkeypatch):
    req, before = c0006()
    after = json.loads(json.dumps(before))
    after["vehicles"][0] = {"year": "2022", "make": "Honda", "model": "Accord", "vin": "1HGCV1F30NA071482"}
    after["endorsements"] = [{"id": "END-1204", "type": "replace_vehicle", "effective_date": "2026-12-20",
                              "status": "BOUND"}]
    assert audit(monkeypatch, req, before, "done", ["END-1204"], after).result == "PASS"


# ---------- 02 · the rules check runs out of tokens ----------


@pytest.mark.xfail(strict=True, reason="needs patches/02-rules-check-out-of-tokens.patch")
def test_02_a_reply_cut_off_at_max_tokens_is_retried_with_more_room():
    client = FakeClient(response("max_tokens", THINKING),
                        response("tool_use", THINKING, tool_use("decision", PROCEED)))
    call = Claude("claude-sonnet-5-5", client=client).complete(
        "system", [{"role": "user", "content": "the request"}], [planner.DECIDE_TOOL], max_tokens=600)
    first, second = client.calls
    assert call.name == "decision" and call.stop_reason == "tool_use"
    assert second["max_tokens"] > first["max_tokens"]
    assert second["messages"] == first["messages"]
    assert call.tokens == 2 * (6000 + 600)


def test_02_a_reply_with_no_tool_call_still_gets_the_nudge():
    text = SimpleNamespace(type="text", text="I think it should proceed.")
    client = FakeClient(response("end_turn", text), response("tool_use", tool_use("decision", PROCEED)))
    call = Claude("claude-sonnet-5-5", client=client).complete(
        "system", [{"role": "user", "content": "the request"}], [planner.DECIDE_TOOL], max_tokens=600)
    assert call.name == "decision"
    assert client.calls[1]["messages"][-1]["content"] == "Call exactly one of the tools now."


@pytest.mark.xfail(strict=True, reason="needs patches/02-rules-check-out-of-tokens.patch")
def test_02_decide_gives_the_model_room_to_think(no_manual):
    req, before = c0035()
    llm = FakeLLM()
    planner.decide(req, before, planner.Gates(), [], llm, FakeTrace())
    assert llm.seen[0]["max_tokens"] >= 4096


@pytest.mark.xfail(strict=True, reason="needs patches/02-rules-check-out-of-tokens.patch")
def test_02_no_decision_escalates_under_its_own_rule_and_logs_why(no_manual):
    req, before = c0035()
    trace = FakeTrace()
    decision = planner.decide(req, before, planner.Gates(), [], FakeLLM(Call("", {}, stop_reason="max_tokens")), trace)
    assert (decision.action, decision.sop_rules) == ("escalate", ["no_decision"])
    assert "max_tokens" in trace.events[-1]["output"]


@pytest.mark.xfail(strict=True, reason="needs patches/02-rules-check-out-of-tokens.patch")
def test_02_judge_formatting_check_has_room_to_think():
    llm = FakeLLM(Call("same_value", {"answers": [{"field": "garaging_street", "same": True}]}))
    fuzzy = {"garaging_street": {"want": "1290 Larkspur Lane", "got": "1290 Larkspur Ln"}}
    assert Judge(None, PANEL, llm, FakeTrace()).all_same(fuzzy)
    assert llm.seen[0]["max_tokens"] >= 2048


# ---------- 03 · settle unsure fields from the policy record before asking ----------


@pytest.mark.xfail(strict=True, reason="needs patches/03-fill-from-policy-before-asking.patch")
@pytest.mark.parametrize("case, path, value", [
    (c0003, "changes.0.last", "Whitfield"),
    (c0035, "changes.0.last", "Dunaway"),
    (c0022, "changes.0.last", "Castellanos"),
    (c0034, "changes.1.last", "Varner"),
    (c0006, "changes.0.old_vin", ALTIMA[3]),
    (c0027, "changes.0.old_vin", "4T105TGM9GA707061"),
    (c0036, "changes.0.old_vin", "JF2ZHSYM2KR266008"),
])
def test_03_the_record_answers_what_intake_was_unsure_of(case, path, value):
    req, before = case()
    planner.fill_from_policy(req, before)
    _, i, name = path.split(".")
    assert getattr(req.changes[int(i)], name) == value
    assert planner.review_paths(req) == []


@pytest.mark.xfail(strict=True, reason="needs patches/03-fill-from-policy-before-asking.patch")
@pytest.mark.parametrize("case, paths", [
    (c0005, ["changes.0.license_no"]),
    (c0014, ["changes.1.license_no"]),
    (c0023, ["changes.1.dob"]),
    (c0024, ["changes.0.dob"]),
])
def test_03_real_review_fields_still_pause(case, paths):
    req, before = case()
    planner.fill_from_policy(req, before)
    assert planner.review_paths(req) == paths


@pytest.mark.xfail(strict=True, reason="needs patches/03-fill-from-policy-before-asking.patch")
def test_03_an_ambiguous_or_contradicted_record_settles_nothing():
    email = "colby.whitfield@homemail.example"
    two = request("C-9001", email, [remove("Natalie", "")], missing=["changes.0.last"])
    planner.fill_from_policy(two, snapshot(email, ["Natalie Castellanos", "Natalie Whitfield"]))
    guess = request("C-9002", email, [remove("Neil", "Smith")], low={"changes.0.last": 0.6})
    planner.fill_from_policy(guess, snapshot(email, DUNAWAYS))
    malibu = request("C-9003", email, [replace("Chevrolet", "Malibu")], missing=["changes.0.old_vin"], documents=BILL)
    planner.fill_from_policy(malibu, snapshot(email, VARNERS, MALIBUS))
    assert (two.changes[0].last, guess.changes[0].last, malibu.changes[0].old_vin) == ("", "Smith", "")
    assert [planner.review_paths(r) for r in (two, guess, malibu)] == [
        ["changes.0.last"], ["changes.0.last"], ["changes.0.old_vin"]]


@pytest.mark.xfail(strict=True, reason="needs patches/03-fill-from-policy-before-asking.patch")
def test_03_c0022_binds_as_one_endorsement():
    req, before = c0022()
    planner.fill_from_policy(req, before)
    assert planner.split_jobs(req, planner.review_paths(req), []) == [([0, 1], False)]


@pytest.mark.xfail(strict=True, reason="needs patches/03-fill-from-policy-before-asking.patch")
def test_03_reader_settles_from_the_record_before_asking(monkeypatch, no_manual):
    req, before = c0003()
    monkeypatch.setattr(Reader, "open_policy", lambda self: "")
    monkeypatch.setattr(verify, "read_policy", lambda *args: before)
    plan = Reader(None, PANEL, req, FakeLLM(), FakeTrace()).read()
    assert plan.action == "proceed" and plan.review_paths == []
    assert req.changes[0].last == "Whitfield"


# ---------- 04 · find the policy by the sender's email ----------

USER, PASSWORD = "fixes-tester", "fixes-pass-2004"


@pytest.fixture(scope="module")
def live_panel(tmp_path_factory):
    db_path = tmp_path_factory.mktemp("panel") / "panel.db"
    port = run.free_port()
    url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "PANEL_DB": str(db_path), "PANEL_USER": USER, "PANEL_PASS": PASSWORD,
           "PANEL_TODAY": "2026-12-09"}
    db.reset(db_path)
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "panel.app:app", "--host", "127.0.0.1", "--port", str(port),
         "--log-level", "warning", "--no-access-log"],
        cwd=ROOT,
        env=env,
    )
    try:
        run.wait_for_panel(url, proc)
        yield Panel(base_url=url, user=USER, password=PASSWORD)
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def read_live(panel, req):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            _, page = recover.open_session(browser, panel)
            return Reader(page, panel, req, FakeLLM(), FakeTrace()).read()
        finally:
            browser.close()


def c0008(sender="brooke_ochoa@netmail.example"):
    req = request("C-0008", sender, [address("2215 S Juniper Ave", "Broken Arrow", "OK", "74012")],
                  low={"effective_date": 0.8}, missing=["policy_id"], effective="2026-12-09")
    req.policy_id = ""
    return req


@pytest.mark.xfail(strict=True, reason="needs patches/04-find-policy-by-sender.patch")
def test_04_no_policy_number_but_the_sender_is_the_insured(live_panel, no_manual):
    req = c0008()
    plan = read_live(live_panel, req)
    assert req.policy_id == "LSM-2186296"
    assert plan.action == "proceed" and plan.before["policy"]["insured_email"] == "brooke_ochoa@netmail.example"


@pytest.mark.parametrize("sender", ["nobody@nowhere.example", "inbox.example", ""])
def test_04_no_policy_number_and_no_single_match_still_escalates(live_panel, no_manual, sender):
    plan = read_live(live_panel, c0008(sender))
    assert (plan.action, plan.reason) == ("escalate", "no policy number to work on")


# ---------- 05 · the Judge audits escalations by rule id ----------


def audit(monkeypatch, req, before, status, bound=(), after=None, **kwargs):
    monkeypatch.setattr(verify, "read_back", lambda *args: before if after is None else after)
    return Judge(None, PANEL, FakeLLM(), FakeTrace()).audit(req, before, status, list(bound), **kwargs)


@pytest.mark.xfail(strict=True, reason="needs patches/05-judge-audits-escalations.patch")
@pytest.mark.parametrize("rules", [["no_decision"], [], ["the writer gave up after 40 steps"], ["has_own_policy"]])
def test_05_an_escalation_citing_no_escalation_rule_is_unsure(monkeypatch, rules):
    req, before = c0035()
    assert audit(monkeypatch, req, before, "escalated", rules=rules).result == "UNSURE"


@pytest.mark.xfail(strict=True, reason="needs patches/05-judge-audits-escalations.patch")
@pytest.mark.parametrize("rule", ["out_of_state_move", "backdated_without_approval", "driver_still_in_household"])
def test_05_an_escalation_citing_a_sop_rule_passes(monkeypatch, rule):
    req, before = c0035()
    assert audit(monkeypatch, req, before, "escalated", rules=[rule]).result == "PASS"


@pytest.mark.xfail(strict=True, reason="needs patches/05-judge-audits-escalations.patch")
@pytest.mark.parametrize("sender, result", [("terrence.dunaway@inbox.example", "UNSURE"),
                                            ("someone.else@inbox.example", "PASS")])
def test_05_wrong_requester_is_checked_on_the_judges_own_read(monkeypatch, sender, result):
    req, before = c0035()
    req.requester_email = sender
    assert audit(monkeypatch, req, before, "escalated", rules=["wrong_requester"]).result == result


@pytest.mark.xfail(strict=True, reason="needs patches/05-judge-audits-escalations.patch (and 01)")
@pytest.mark.parametrize("model, result", [("Altima", "UNSURE"), ("Maxima", "PASS")])
def test_05_target_not_found_is_checked_with_the_same_matching(monkeypatch, model, result):
    req, before = c0006()
    req.changes[0].old_model = model
    assert audit(monkeypatch, req, before, "escalated", rules=["target_not_found"]).result == result


@pytest.mark.xfail(strict=True, reason="needs patches/05-judge-audits-escalations.patch")
@pytest.mark.parametrize("change", [add("Rochelle", "Dyer", "1969-10-30", "942615708"), remove("Neil", "Dunaway"),
                                    address()])
def test_05_a_no_change_claim_fails_when_the_request_is_not_on_the_policy(monkeypatch, change):
    email = "terrence.dunaway@inbox.example"
    req, before = request("C-0013", email, [change]), snapshot(email, DUNAWAYS)
    assert audit(monkeypatch, req, before, "done").result == "FAIL"


@pytest.mark.parametrize("change", [add("Neil", "Dunaway", "1980-01-01", "D200"),
                                    address("100 Main St", "Tulsa", "OK", "74103")])
def test_05_a_no_change_claim_passes_when_the_request_is_already_true(monkeypatch, change):
    email = "terrence.dunaway@inbox.example"
    req, before = request("C-0010", email, [change]), snapshot(email, DUNAWAYS)
    assert audit(monkeypatch, req, before, "done").result == "PASS"


@pytest.mark.xfail(strict=True, reason="needs patches/05-judge-audits-escalations.patch")
def test_05_writer_stop_carries_the_rule_id():
    req, _ = c0036()
    page = StubPage("ERR 0x32: Backdated change requires an approval code")
    stopped = Writer(page, PANEL, req, FakeLLM(), FakeTrace()).write("goal", req.changes)
    assert stopped[0] == "stopped" and stopped[2] == ["backdated_without_approval"]


@pytest.mark.xfail(strict=True, reason="needs patches/05-judge-audits-escalations.patch")
@pytest.mark.parametrize("rules, verdict", [(["out_of_state_move"], "PASS"), (["no_decision"], "UNSURE")])
def test_05_endorse_hands_the_judge_rule_ids_only(monkeypatch, rules, verdict):
    req, before = c0035()
    plan = Plan("escalate", f"{rules[0]}: the reasoning the Judge must never see", before, rules=rules)
    seen = []
    original = Judge.audit

    def spy(self, *args, **kwargs):
        seen.append((args, kwargs))
        return original(self, *args, **kwargs)

    monkeypatch.setattr(recover, "open_session", lambda browser, panel: (None, None))
    monkeypatch.setattr(loop, "Reader", lambda *args: SimpleNamespace(read=lambda: plan))
    monkeypatch.setattr(verify, "read_back", lambda *args: before)
    monkeypatch.setattr(Judge, "audit", spy)
    outcome = loop.Endorse(req, PANEL, FakeLLM(), FakeTrace(), lambda paths: {}, None).run()
    assert outcome.status == "escalated"
    assert ("judge unsure" in outcome.reason) == (verdict == "UNSURE")
    assert "the reasoning the Judge must never see" not in json.dumps(seen, default=str)
    assert rules in [list(v) for args, kwargs in seen for v in (*args, *kwargs.values()) if isinstance(v, list)]


# ---------- 06 · the Judge flags extra endorsements ----------


def bound(before, drivers, *ids, effective="2026-12-12", **policy):
    after = json.loads(json.dumps(before))
    after["policy"].update(policy)
    after["drivers"] = drivers
    after["endorsements"] += [{"id": i, "type": "combined", "effective_date": effective, "status": "BOUND"}
                              for i in ids]
    return after


HECTOR = {"name": "Hector Lucero", "dob": "1998-08-03", "license_no": "074529183", "license_state": "OK",
          "relation": "other"}


@pytest.mark.xfail(strict=True, reason="needs patches/06-judge-flags-extra-endorsements.patch (and 03, 05)")
def test_06_two_endorsements_after_a_needless_pause_are_flagged(monkeypatch):
    req, before = c0022("Castellanos")
    after = bound(before, [before["drivers"][0], HECTOR], "END-1204", "END-1205")
    verdict = audit(monkeypatch, req, before, "done", ["END-1204", "END-1205"], after)
    assert verdict.result == "UNSURE" and "2 new endorsements" in verdict.reason


@pytest.mark.xfail(strict=True, reason="needs patches/06-judge-flags-extra-endorsements.patch (and 03, 05)")
def test_06_two_endorsements_for_a_clear_request_are_flagged(monkeypatch):
    email = "dana.whitcombe@mailbox.example"
    req = request("C-9004", email, [address()], effective="2026-12-12")
    before = snapshot(email, ["Dana Whitcombe"])
    new = {"garaging_street": "1640 Calle Ponderosa", "garaging_city": "Santa Fe", "garaging_state": "NM",
           "garaging_zip": "87505"}
    after = bound(before, before["drivers"], "END-1204", "END-1205", **new)
    assert audit(monkeypatch, req, before, "done", ["END-1204", "END-1205"], after).result == "UNSURE"


def test_06_a_real_pause_may_split_into_two_endorsements(monkeypatch):
    req, before = c0014("N12345678")
    adriana = {"name": "Adriana Navarro", "dob": "1984-05-09", "license_no": "N12345678", "license_state": "OK",
               "relation": "spouse"}
    new = {"garaging_street": "1640 Calle Ponderosa", "garaging_city": "Santa Fe", "garaging_state": "NM",
           "garaging_zip": "87505"}
    after = bound(before, [*before["drivers"], adriana], "END-1204", "END-1205", effective="2026-12-15", **new)
    assert audit(monkeypatch, req, before, "done", ["END-1204", "END-1205"], after).result == "PASS"


# ---------- 07 · prompt caching ----------


@pytest.mark.xfail(strict=True, reason="needs patches/07-prompt-caching.patch (and 02, 05)")
def test_07_writer_caches_the_system_and_the_goal_and_nothing_else():
    req, _ = c0035()
    client = FakeClient(response("tool_use", tool_use("escalate", {"reason": "stop here"}),
                                 cache_read_input_tokens=0, cache_creation_input_tokens=900))
    trace = FakeTrace()
    Writer(StubPage(), PANEL, req, Claude("claude-sonnet-5-5", client=client), trace).write("Remove Neil.", req.changes)
    [sent] = client.calls
    assert "cache_control" not in sent
    [system] = sent["system"]
    assert system["cache_control"] == {"type": "ephemeral"}
    goal, rest = sent["messages"][0]["content"]
    assert goal["text"].startswith("GOAL\nRemove Neil.") and goal["cache_control"] == {"type": "ephemeral"}
    assert rest["text"].startswith("DONE SO FAR") and "cache_control" not in rest
    assert json.dumps(sent, default=str).count("cache_control") == 2
    assert "cache write 900" in trace.events[0]["output"]


@pytest.mark.xfail(strict=True, reason="needs patches/07-prompt-caching.patch (and 02, 05)")
def test_07_call_records_cache_tokens_and_prices_them():
    client = FakeClient(response("tool_use", tool_use("decision", PROCEED), input_tokens=300, output_tokens=200,
                                 cache_read_input_tokens=5000, cache_creation_input_tokens=0))
    call = Claude("claude-sonnet-5-5", client=client).complete("system", [{"role": "user", "content": "x"}], [])
    assert (call.cache_read, call.cache_write, call.tokens) == (5000, 0, 5500)
    assert call.cost_usd == pytest.approx((300 * 2.0 + 200 * 10.0 + 5000 * 0.10) / 1_000_000)


@pytest.mark.xfail(strict=True, reason="needs patches/07-prompt-caching.patch (and 02, 05)")
def test_07_decide_puts_the_static_sops_before_the_case(no_manual):
    req, before = c0035()
    llm = FakeLLM()
    planner.decide(req, before, planner.Gates(), [], llm, FakeTrace())
    [seen] = llm.seen
    sops = planner.load_sops()
    assert sops in seen["system"]
    assert sops not in json.dumps(seen["messages"])
    assert seen["messages"][0]["content"].startswith("REQUEST")
