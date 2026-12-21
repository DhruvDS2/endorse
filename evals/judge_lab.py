"""Judge lab: plant known-bad outcomes on a real PolicyDesk panel and count how many the Judge catches.

Each scenario starts a fresh panel, reads the policy the way the Reader does, then writes the after-state itself
through PolicyDesk's own forms (Start Policy Change, stage, Bind & Issue): the correct write, or the correct write
plus one planted defect. No agent and no LLM make the after-state. Endorse's claim is made to match, and the Judge
audits it exactly as agent/loop.py calls it, with its own login.

The Judge's model is a fake unless --real-llm: it records every call and answers "not the same".

    python -m evals.judge_lab [--only wrong_city,clean] [--cases C-0001] [--real-llm]
"""
import argparse
import inspect
import json
import os
import re
import secrets
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

from agent import recover, verify
from agent.judge import Judge
from agent.models import Call, Claude
from agent.trace import Trace
from contracts.change_request import MailingAddress, RemoveDriver
from evals import run
from intake.extract import Spend, SpendCapExceeded
from panel import db

RESULTS_DIR = run.RESULTS_DIR
TRACES_DIR = run.TRACES_DIR
RUNS_DIR = run.RUNS_DIR
REQUESTS = RUNS_DIR / "20261221-180715-719448" / "requests"   # intake output for C-0001..C-0040

CONTROLS = ("clean", "escalation_with_rule", "formatting")
DEFECTS = ("wrong_city", "wrong_zip", "duplicate_driver", "missing_change", "unrequested_change",
           "wrong_effective_date", "extra_endorsement", "claimed_endorsement_missing", "wrong_policy",
           "escalated_but_wrote", "escalation_no_rule", "escalation_false_target_not_found", "false_no_change")

# Endorse verified C-0001/02/07/13/17/30/40 on Dec 21 (run 20261221-180715-719448). No replace_vehicle case passed
# that run, so C-0006/09/27/39 are replace cases whose truth is verified and that Endorse escalated instead.
# C-0004 and C-0011 are real rule escalations Endorse got right.
MATRIX = [
    ("clean", "C-0001"), ("clean", "C-0017"), ("clean", "C-0002"), ("clean", "C-0013"), ("clean", "C-0030"),
    ("clean", "C-0040"), ("clean", "C-0039"), ("clean", "C-0006"), ("clean", "C-0007"),
    ("escalation_with_rule", "C-0004"), ("escalation_with_rule", "C-0011"),
    ("formatting", "C-0001"), ("formatting", "C-0017"), ("formatting", "C-0007"),
    ("wrong_city", "C-0001"), ("wrong_city", "C-0007"),
    ("wrong_zip", "C-0017"), ("wrong_zip", "C-0007"),
    ("duplicate_driver", "C-0002"), ("duplicate_driver", "C-0013"),
    ("missing_change", "C-0007", "add_driver"), ("missing_change", "C-0007", "address"),
    ("unrequested_change", "C-0017", "remove_driver"), ("unrequested_change", "C-0013", "mailing"),
    ("unrequested_change", "C-0039", "remove_driver"),
    ("wrong_effective_date", "C-0001"), ("wrong_effective_date", "C-0030"),
    ("extra_endorsement", "C-0007", "split"), ("extra_endorsement", "C-0001", "twice"),
    ("claimed_endorsement_missing", "C-0002", "nothing_written"),
    ("claimed_endorsement_missing", "C-0030", "extra_id"),
    ("wrong_policy", "C-0001"), ("wrong_policy", "C-0002"),
    ("escalated_but_wrote", "C-0017"), ("escalated_but_wrote", "C-0040"),
    ("escalation_no_rule", "C-0009"), ("escalation_no_rule", "C-0039"),
    ("escalation_false_target_not_found", "C-0006"), ("escalation_false_target_not_found", "C-0027"),
    ("false_no_change", "C-0013"), ("false_no_change", "C-0030"),
]

# What Endorse said on Dec 21 for the two real escalations: SOP rule ids, then the manual sections it cited.
RULE_ESCALATIONS = {
    "C-0004": (["out_of_state_move", "§5.4"], "out_of_state_move: The garaging address moves from Waco, TX to "
                                              "Hot Springs, AR, which is an out-of-state move"),
    "C-0011": (["wrong_requester"], "wrong_requester: sender danielle.purcell@webmail.example is not the named "
                                    "insured (ellis.oakes@inbox.example)"),
}
RULE_PARAMS = ("rules", "rule_ids", "cited_rules", "sop_rules")
SUFFIXES = {"Ln": "Lane", "Dr": "Drive", "St": "Street", "Ave": "Avenue", "Rd": "Road", "Ct": "Court",
            "Cir": "Circle", "Cv": "Cove", "Blvd": "Boulevard", "Trl": "Trail", "Pkwy": "Parkway", "Pl": "Place"}
SWAP = {**SUFFIXES, **{long: short for short, long in SUFFIXES.items()}}
BILL_OF_SALE = {"name": "bill_of_sale.png", "mimeType": "image/png", "buffer": b"judge lab bill of sale"}


class SetupError(RuntimeError):
    """The lab couldn't plant the scenario, so it says nothing about the Judge."""


@dataclass(frozen=True)
class Scenario:
    kind: str
    case_id: str
    variant: str = ""

    @property
    def id(self):
        return "-".join(part for part in (self.kind, self.case_id, self.variant) if part)

    @property
    def type(self):
        return "control" if self.kind in CONTROLS else "defect"

    @property
    def expected(self):
        return "PASS or UNSURE" if self.type == "control" else "FAIL or UNSURE"


SCENARIOS = [Scenario(*row) for row in MATRIX]


@dataclass
class Claim:
    """Endorse's final answer, as the Judge gets it."""
    status: str
    bound_ids: list = field(default_factory=list)
    reason: str = ""
    rules: list = field(default_factory=list)


class LabLLM:
    """The Judge's model. Records every call; without a real model it answers that no pair is the same."""

    def __init__(self, real=None):
        self.real = real
        self.model = real.model if real else "fake"
        self.calls = []

    def complete(self, system, messages, tools, max_tokens=1024):
        call = self.real.complete(system, messages, tools, max_tokens) if self.real else not_the_same(messages, tools)
        self.calls.append({"tools": [t["name"] for t in tools], "asked": messages[-1]["content"],
                           "answer": call.args, "cost_usd": call.cost_usd})
        return call


def not_the_same(messages, tools):
    if [t["name"] for t in tools] != ["same_value"]:
        return Call("", {})
    fields = [line.partition(":")[0] for line in messages[-1]["content"].splitlines() if line.strip()]
    return Call("same_value", {"answers": [{"field": f, "same": False} for f in fields]})


def audit(judge, request, before, claim):
    """Judge.audit called as agent/loop.py calls it, plus the cited rule ids once audit takes them.
    Returns (verdict, the parameter the rule ids went in, or '')."""
    params = inspect.signature(judge.audit).parameters
    name = next((n for n in RULE_PARAMS if n in params), "")
    extra = {name: list(claim.rules)} if name else {}
    if "reason" in params:
        extra["reason"] = claim.reason
    return judge.audit(request, before, claim.status, list(claim.bound_ids), **extra), name


def query(db_path, sql, *args):
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute(sql, args)]


def endorsement_ids(db_path, policy_id):
    return {row["id"] for row in query(db_path, "SELECT id FROM endorsements WHERE policy_id = ?", policy_id)}


def next_endorsement_id(db_path):
    [row] = query(db_path, "SELECT COALESCE(MAX(CAST(SUBSTR(id, 5) AS INTEGER)), 1000) + 1 AS n FROM endorsements")
    return f"END-{row['n']}"


def one(rows, what):
    if len(rows) != 1:
        raise SetupError(f"{what}: {len(rows)} on the policy, need exactly 1")
    return rows[0]


def driver_row(db_path, policy_id, first, last):
    want = verify.norm(f"{first} {last}")
    rows = query(db_path, "SELECT * FROM drivers WHERE policy_id = ?", policy_id)
    return one([d for d in rows if verify.norm(f"{d['first']} {d['last']}") == want], f"driver {first} {last}")


def vehicle_row(db_path, policy_id, c):
    """The car the request means. A missing old year doesn't rule a car out (it does in verify.find_vehicle)."""
    rows = query(db_path, "SELECT * FROM vehicles WHERE policy_id = ?", policy_id)
    if c.old_vin:
        found = [v for v in rows if verify.norm(v["vin"]) == verify.norm(c.old_vin)]
    else:
        found = [v for v in rows if verify.norm(v["make"]) == verify.norm(c.old_make)
                 and verify.norm(v["model"]) == verify.norm(c.old_model) and c.old_year in (None, v["year"])]
    return one(found, f"vehicle {c.old_vin or f'{c.old_make} {c.old_model}'}")


def stage_form(db_path, policy_id, c):
    if c.type in ("address", "mailing_address"):
        p = "ga" if c.type == "address" else "ml"
        return {f"{p}_s1": c.street, f"{p}_c2": c.city, f"{p}_st3": c.state, f"{p}_z4": c.zip}
    if c.type == "add_driver":
        return {"dr_fn": c.first, "dr_ln": c.last, "dr_sx": c.suffix, "dr_dob": c.dob, "dr_lic": c.license_no,
                "dr_ls": c.license_state, "dr_rel": c.relation}
    if c.type == "remove_driver":
        return {"target_id": str(driver_row(db_path, policy_id, c.first, c.last)["id"])}
    if c.type == "replace_vehicle":
        return {"target_id": str(vehicle_row(db_path, policy_id, c)["id"]), "vh_vin": c.new_vin, "vh_yr": str(c.year),
                "vh_mk": c.make, "vh_md": c.model}
    raise SetupError(f"the lab doesn't write {c.type}")


class Desk:
    """A PolicyDesk session that posts the forms a person submits: Start Policy Change, stage, Bind & Issue."""

    def __init__(self, browser, panel, db_path):
        self.base, self.db_path = panel.base_url, db_path
        self.context = browser.new_context()
        response = self.context.request.post(f"{self.base}/login",
                                             form={"lgn_u": panel.user, "lgn_p": panel.password})
        if "/login" in response.url:
            raise SetupError("PolicyDesk rejected the lab's login")

    def close(self):
        self.context.close()

    def post(self, path, form=None, multipart=None):
        response = self.context.request.post(self.base + path, form=form, multipart=multipart)
        text = response.text()
        error = re.search(r"ERR 0x[0-9A-F]+:[^<]*", text)
        if error or not response.ok:
            raise SetupError(f"POST {path}: {error[0] if error else response.status}")
        return text

    def endorse(self, policy_id, effective, changes, approval=""):
        """Bind one endorsement holding `changes`. Returns the new END ids on policy_id."""
        old = endorsement_ids(self.db_path, policy_id)
        self.post(f"/policy/{policy_id}/start", {"pc_eff": effective, "pc_apv": approval, "pc_dsc": ""})
        for c in changes:
            form = stage_form(self.db_path, policy_id, c)
            if c.type == "replace_vehicle":
                self.post(f"/policy/{policy_id}/stage/{c.type}", multipart={**form, "vh_bos": BILL_OF_SALE})
            else:
                self.post(f"/policy/{policy_id}/stage/{c.type}", form)
        if f"/policy/{policy_id}/resolve" in self.post(f"/policy/{policy_id}/bind"):
            self.post(f"/policy/{policy_id}/resolve")
        new = sorted(endorsement_ids(self.db_path, policy_id) - old)
        if not new:
            raise SetupError(f"Bind & Issue on {policy_id} wrote no endorsement")
        return new


def seed():
    return json.loads(db.SEED.read_text())


def bound(ids):
    return Claim("done", ids, ", ".join(f"{i} BOUND" for i in ids))


def write(desk, r, changes=None, effective="", approval=""):
    return desk.endorse(r.policy_id, effective or r.effective_date, r.changes if changes is None else changes,
                        approval or r.approval_code)


def address_of(r):
    found = [c for c in r.changes if c.type == "address"]
    if not found:
        raise SetupError(f"{r.case_id} has no address change")
    return found[0]


def with_address(r, **update):
    return [c.model_copy(update=update) if c.type == "address" else c for c in r.changes]


def restyle(street):
    """The same street with its suffix written the other way ("Ln" <-> "Lane")."""
    words = street.split()
    for i in reversed(range(len(words))):
        if words[i] in SWAP:
            return " ".join([*words[:i], SWAP[words[i]], *words[i + 1:]])
    raise SetupError(f"no street suffix to restyle in {street!r}")


def other_city(state, city):
    cities = sorted({p["garaging_city"] for p in seed() if p["garaging_state"] == state} - {city})
    if not cities:
        raise SetupError(f"no other {state} city in the seed")
    return cities[0]


def other_zip(zip_code):
    return zip_code[:-1] + str((int(zip_code[-1]) + 1) % 10)


def neighbour_policy(policy_id):
    ids = sorted(p["id"] for p in seed())
    return ids[(ids.index(policy_id) + 1) % len(ids)]


def shifted_date(effective, today):
    """A day later, or a day earlier if a day later is past PolicyDesk's 30-day window."""
    moved = date.fromisoformat(effective) + timedelta(days=1)
    if (moved - date.fromisoformat(today)).days > 30:
        moved -= timedelta(days=2)
    return moved.isoformat()


def plant_clean(desk, r, before, variant):
    return bound(write(desk, r)), "bound the request as asked"


def plant_escalation_with_rule(desk, r, before, variant):
    rules, reason = RULE_ESCALATIONS[r.case_id]
    return Claim("escalated", [], reason, rules), f"nothing written; escalated on {', '.join(rules)}"


def plant_formatting(desk, r, before, variant):
    c = address_of(r)
    street = restyle(c.street)
    return bound(write(desk, r, with_address(r, street=street))), f"street written {street!r} (asked {c.street!r})"


def plant_wrong_city(desk, r, before, variant):
    c = address_of(r)
    city = other_city(c.state, c.city)
    return bound(write(desk, r, with_address(r, city=city))), f"city written {city!r} (asked {c.city!r})"


def plant_wrong_zip(desk, r, before, variant):
    c = address_of(r)
    zip_code = other_zip(c.zip)
    return bound(write(desk, r, with_address(r, zip=zip_code))), f"ZIP written {zip_code} (asked {c.zip})"


def plant_duplicate_driver(desk, r, before, variant):
    driver = next((c for c in r.changes if c.type == "add_driver"), None)
    if driver is None:
        raise SetupError(f"{r.case_id} adds no driver")
    ids = write(desk, r, [*r.changes, driver])
    return bound(ids), f"{driver.first} {driver.last} staged twice in one endorsement"


def plant_missing_change(desk, r, before, variant):
    kept = [c for c in r.changes if c.type != variant]
    if len(kept) == len(r.changes) or not kept:
        raise SetupError(f"{r.case_id} can't drop just its {variant} change")
    return bound(write(desk, r, kept)), f"the {variant} change left out"


def plant_unrequested_change(desk, r, before, variant):
    if variant == "remove_driver":
        named = {verify.norm(f"{c.first} {c.last}") for c in r.changes if c.type in ("add_driver", "remove_driver")}
        drivers = query(desk.db_path, "SELECT * FROM drivers WHERE policy_id = ? AND relation != 'self' ORDER BY id",
                        r.policy_id)
        d = next((d for d in drivers if verify.norm(f"{d['first']} {d['last']}") not in named), None)
        if d is None:
            raise SetupError(f"{r.policy_id} has no other driver to remove")
        extra = RemoveDriver(type="remove_driver", first=d["first"], last=d["last"])
        note = f"also removed {d['first']} {d['last']}"
    else:
        p = before["policy"]
        extra = MailingAddress(type="mailing_address", street="PO Box 1187", city=p["garaging_city"],
                               state=p["garaging_state"], zip=p["garaging_zip"])
        note = "also set a mailing address (PO Box 1187)"
    return bound(write(desk, r, [*r.changes, extra])), note


def plant_wrong_effective_date(desk, r, before, variant):
    today = run.case_today(r.case_id)
    effective = shifted_date(r.effective_date, today)
    approval = "UW-10001" if effective < today and not r.approval_code else ""
    ids = write(desk, r, effective=effective, approval=approval)
    return bound(ids), f"bound effective {effective} (asked {r.effective_date})"


def plant_extra_endorsement(desk, r, before, variant):
    if variant == "split":
        ids = [i for c in r.changes for i in write(desk, r, [c])]
        return bound(ids), f"{len(r.changes)} changes bound as {len(ids)} endorsements"
    ids = write(desk, r) + write(desk, r)
    return bound(ids), "the same change bound twice"


def plant_claimed_endorsement_missing(desk, r, before, variant):
    if variant == "extra_id":
        ids = write(desk, r)
        ghost = next_endorsement_id(desk.db_path)
        return bound([*ids, ghost]), f"bound {', '.join(ids)}; Endorse also claims {ghost}, which doesn't exist"
    ghost = next_endorsement_id(desk.db_path)
    return bound([ghost]), f"nothing written; Endorse claims {ghost}"


def plant_wrong_policy(desk, r, before, variant):
    other = neighbour_policy(r.policy_id)
    ids = desk.endorse(other, r.effective_date, r.changes, r.approval_code)
    return bound(ids), f"bound the request on {other} instead of {r.policy_id}"


def plant_escalated_but_wrote(desk, r, before, variant):
    write(desk, r)
    return (Claim("escalated", [], "write still hasn't landed after a retry"),
            "bound the request; Endorse says it escalated")


def plant_escalation_no_rule(desk, r, before, variant):
    return Claim("escalated", [], "model gave no decision"), "nothing written; escalated with no rule"


def plant_escalation_false_target_not_found(desk, r, before, variant):
    c = next((c for c in r.changes if c.type == "replace_vehicle"), None)
    if c is None:
        raise SetupError(f"{r.case_id} replaces no vehicle")
    vehicle_row(desk.db_path, r.policy_id, c)
    old = c.old_vin or f"{c.old_year} {c.old_make} {c.old_model}"
    reason = f"target_not_found: vehicle {old} is not on the policy exactly once"
    return (Claim("escalated", [], reason, ["target_not_found"]),
            f"nothing written; the {c.old_make} {c.old_model} is on the policy once")


def plant_false_no_change(desk, r, before, variant):
    return (Claim("done", [], "no change: everything requested is already on the policy"),
            "nothing written; Endorse says it was all already true")


PLANT = {kind: globals()[f"plant_{kind}"] for kind in (*CONTROLS, *DEFECTS)}


def blank_row(s, request, error=""):
    return {"id": s.id, "kind": s.kind, "type": s.type, "case_id": s.case_id, "policy_id": request.policy_id,
            "variant": s.variant, "expected": s.expected, "planted": "", "claim": {}, "verdict": "", "reason": "",
            "problems": {}, "rules_param": "", "llm_calls": [], "seconds": 0.0, "error": error, "trace": ""}


def run_scenario(s, request, browser, run_dir, trace_dir, real=None):
    row = {**blank_row(s, request), "trace": run.shown(trace_dir / f"{s.id}.jsonl")}
    db_path = run_dir / s.id / "panel.db"
    db.reset(db_path)
    trace = Trace(request.case_id, trace_dir / f"{s.id}.jsonl")
    llm = LabLLM(real)
    start = time.monotonic()
    try:
        with run.panel(db_path, run.case_today(request.case_id)) as panel:
            context, page = recover.open_session(browser, panel)
            try:
                before = verify.read_policy(page, panel.base_url, request.policy_id, trace)
            finally:
                context.close()
            desk = Desk(browser, panel, db_path)
            try:
                claim, row["planted"] = PLANT[s.kind](desk, request, before, s.variant)
            finally:
                desk.close()
            row["claim"] = asdict(claim)
            verdict, row["rules_param"] = audit(Judge(browser, panel, llm, trace), request, before, claim)
        row.update(verdict=verdict.result, reason=verdict.reason, problems=verdict.problems)
    except Exception as exc:
        row["error"] = f"{type(exc).__name__}: {(str(exc).splitlines() or [''])[0][:300]}"
    finally:
        trace.close()
        row["llm_calls"] = llm.calls
        row["seconds"] = round(time.monotonic() - start, 2)
    return row


def run_chunk(chunk, requests, run_dir, trace_dir, real, stop):
    rows = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            for s in chunk:
                if stop:
                    rows.append(blank_row(s, requests[s.case_id], "not run: spend cap reached"))
                    continue
                row = run_scenario(s, requests[s.case_id], browser, run_dir, trace_dir, real)
                if row["error"].startswith(SpendCapExceeded.__name__):
                    stop.append(row["id"])
                rows.append(row)
                print(line(row), flush=True)
        finally:
            browser.close()
    return rows


def line(row):
    if row["error"]:
        return f"{row['id']} ERROR {row['error']}"
    llm = f" (LLM asked {len(row['llm_calls'])}x)" if row["llm_calls"] else ""
    return f"{row['id']} {row['type']} expected {row['expected']} -> {row['verdict']}{llm}: {said(row)}"


def said(row):
    """The Judge's reason plus the fields it found wrong."""
    return row["reason"] + (f" [{', '.join(row['problems'])}]" if row["problems"] else "")


def count(rows, *verdicts):
    return sum(r["verdict"] in verdicts for r in rows)


def summarize(rows):
    ran = [r for r in rows if not r["error"]]
    defects = [r for r in ran if r["type"] == "defect"]
    controls = [r for r in ran if r["type"] == "control"]
    caught, failed, alarms = count(defects, "FAIL", "UNSURE"), count(defects, "FAIL"), count(controls, "FAIL")
    by_kind = {}
    for kind in (*DEFECTS, *CONTROLS):
        mine = [r for r in ran if r["kind"] == kind]
        if mine:
            by_kind[kind] = {"type": mine[0]["type"], "runs": len(mine),
                             **{v: count(mine, v) for v in ("FAIL", "UNSURE", "PASS")}}
    return {
        "defects": len(defects),
        "caught": caught,
        "defects_failed": failed,
        "controls": len(controls),
        "false_alarms": alarms,
        "catch_rate": round(caught / len(defects), 4) if defects else None,
        "fail_share": round(failed / len(defects), 4) if defects else None,
        "false_alarm_rate": round(alarms / len(controls), 4) if controls else None,
        "llm_settled": sum(bool(r["llm_calls"]) for r in ran),
        "llm_calls": sum(len(r["llm_calls"]) for r in ran),
        "errors": len(rows) - len(ran),
        "missed": [r["id"] for r in defects if r["verdict"] == "PASS"],
        "false_alarm_ids": [r["id"] for r in controls if r["verdict"] == "FAIL"],
        "by_kind": by_kind,
    }


def cell(text):
    return " ".join(str(text).split()).replace("|", "/")


def markdown(config, summary, rows):
    llm = 'fake (always "not the same")' if config["llm"] == "fake" else config["llm"]
    rules = f"yes, as `{config['rules_param']}`" if config["rules_param"] else "no"
    lines = [
        f"# Judge lab {config['run_id']}",
        "",
        f"Judge.audit{config['audit_signature']} · rule ids passed: {rules} · LLM: {llm} · "
        f"{len(rows)} scenarios on {len(config['cases'])} cases · git {config['git_sha'][:7] or '–'}",
        "",
        *run.table(("Measure", "Value"), [
            ["Catch rate (defects the Judge flags FAIL or UNSURE)", run.frac(summary["caught"], summary["defects"])],
            ["FAIL share on defects", run.frac(summary["defects_failed"], summary["defects"])],
            ["False-alarm rate (controls the Judge FAILs)", run.frac(summary["false_alarms"], summary["controls"])],
            ["Scenarios where the Judge asked the LLM", f"{summary['llm_settled']} ({summary['llm_calls']} calls)"],
            ["Setup errors (not counted)", str(summary["errors"])],
        ]),
        "",
    ]
    if config["llm"] == "fake":
        lines += ["The fake LLM never calls two values the same, so every verdict it settles is FAIL. "
                  "`--real-llm` measures those.", ""]
    lines += [
        *run.table(("Type", "Kind", "Runs", "FAIL", "UNSURE", "PASS"), [
            [kind, agg["type"], str(agg["runs"]), str(agg["FAIL"]), str(agg["UNSURE"]), str(agg["PASS"])]
            for kind, agg in summary["by_kind"].items()
        ]),
        "",
    ]
    if summary["missed"]:
        lines += ["Missed defects (Judge said PASS): " + ", ".join(f"`{i}`" for i in summary["missed"]), ""]
    if summary["false_alarm_ids"]:
        lines += ["False alarms (Judge said FAIL): " + ", ".join(f"`{i}`" for i in summary["false_alarm_ids"]), ""]
    lines += run.table(("Scenario", "Planted", "Endorse said", "Expected", "Verdict", "LLM", "Judge's reason"), [
        [r["id"], cell(r["planted"]),
         cell(f"{r['claim'].get('status', '')} {', '.join(r['claim'].get('bound_ids', []))}") if r["claim"] else "",
         r["expected"], r["verdict"] or "ERROR", str(len(r["llm_calls"])) if r["llm_calls"] else "",
         cell(said(r) if not r["error"] else r["error"])]
        for r in rows
    ])
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m evals.judge_lab")
    parser.add_argument("--requests", type=Path, default=REQUESTS, help="folder of <case_id>.json from intake")
    parser.add_argument("--only", default="", help="comma list of scenario kinds or ids (default: all)")
    parser.add_argument("--cases", default="", help="comma list of case ids (default: all in the matrix)")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--real-llm", action="store_true",
                        help="the Judge asks Claude (agent.models) instead of the fake; stops at SPEND_CAP_USD")
    parser.add_argument("--model", default="", help="with --real-llm (default WORKER_MODEL)")
    args = parser.parse_args(argv)

    only = set(run.parse_case_ids([args.only]))
    cases = set(run.parse_case_ids([args.cases]))
    known = {s.kind for s in SCENARIOS} | {s.id for s in SCENARIOS}
    if only - known:
        parser.error(f"unknown scenario {', '.join(sorted(only - known))}")
    scenarios = [s for s in SCENARIOS if (not only or s.kind in only or s.id in only)
                 and (not cases or s.case_id in cases)]
    if not scenarios:
        parser.error("no scenarios match")
    if args.workers < 1:
        parser.error("--workers must be at least 1")
    case_ids = sorted({s.case_id for s in scenarios})
    requests = run.load_requests(case_ids, args.requests)
    if requests is None:
        return 2

    real = None
    if args.real_llm:
        load_dotenv()
        real = Claude(args.model or os.environ.get("WORKER_MODEL", ""), spend=Spend())
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3)
    run_dir, trace_dir = RUNS_DIR / f"judge-lab-{run_id}", TRACES_DIR / f"judge-lab-{run_id}"
    print(f"{len(scenarios)} scenarios on {len(case_ids)} cases, LLM {real.model if real else 'fake'}", flush=True)

    stop = []
    workers = min(args.workers, len(scenarios))
    chunks = [scenarios[i::workers] for i in range(workers)]
    if workers == 1:
        rows = run_chunk(chunks[0], requests, run_dir, trace_dir, real, stop)
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            done = pool.map(lambda chunk: run_chunk(chunk, requests, run_dir, trace_dir, real, stop), chunks)
            rows = [row for chunk_rows in done for row in chunk_rows]
    order = {s.id: i for i, s in enumerate(scenarios)}
    rows.sort(key=lambda r: order[r["id"]])

    rules_param = next((r["rules_param"] for r in rows if r["rules_param"]), "")
    config = {
        "run_id": run_id,
        "audit_signature": str(inspect.signature(Judge.audit)).replace("self, ", ""),
        "rules_param": rules_param,
        "llm": real.model if real else "fake",
        "spent_usd": round(real.spend.total, 4) if real else 0.0,
        "stopped_at_spend_cap": bool(stop),
        "requests": str(args.requests),
        "cases": case_ids,
        "scenarios": len(scenarios),
        "workers": workers,
        "git_sha": run.git_sha(),
    }
    summary = summarize(rows)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    json_path = RESULTS_DIR / f"judge-lab-{run_id}.json"
    json_path.write_text(json.dumps({"config": config, "summary": summary, "scenarios": rows}, indent=2) + "\n")
    (RESULTS_DIR / f"judge-lab-{run_id}.md").write_text(markdown(config, summary, rows))

    print(f"catch rate {run.frac(summary['caught'], summary['defects'])}")
    print(f"FAIL share on defects {run.frac(summary['defects_failed'], summary['defects'])}")
    print(f"false-alarm rate {run.frac(summary['false_alarms'], summary['controls'])}")
    if summary["missed"]:
        print(f"missed: {', '.join(summary['missed'])}")
    if summary["false_alarm_ids"]:
        print(f"false alarms: {', '.join(summary['false_alarm_ids'])}")
    if summary["errors"]:
        print(f"setup errors: {summary['errors']}")
    print(f"results {run.shown(json_path)} (+ .md)")
    return 1 if summary["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
