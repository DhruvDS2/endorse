"""Turning a ChangeRequest into a decision and a plan, before the browser touches anything.

gates        hard SOP rules checked in code (wrong requester, driver under 16, already listed, target not on policy)
decide       Claude reads the SOPs + the servicing-manual sections retrieve() finds and says proceed / escalate /
             no_change, citing section ids. A code gate always wins; Claude can only add an escalation.
review_paths fields a human must fill (low confidence or missing), from intake's own rule
split_jobs   clear changes first, then ask the human, then the paused changes as a second endorsement
goal         the instructions the browser loop follows for one job
"""
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

from intake.extract import needs_review

from agent.verify import find_driver, find_vehicle, full_name, norm

ROOT = Path(__file__).resolve().parent.parent
SOPS_DIR = ROOT / "sops"


@dataclass
class Gates:
    escalate: str = ""          # reason, if a hard rule blocks the whole case
    rule: str = ""              # SOP rule id behind the escalation
    skip: list = field(default_factory=list)    # change indexes already in place (already_listed)
    notes: list = field(default_factory=list)   # e.g. youthful driver, goes in the Description field


@dataclass
class Decision:
    action: str                 # proceed | escalate | no_change
    reason: str = ""
    sop_rules: list = field(default_factory=list)
    sections: list = field(default_factory=list)


def age_on(dob, effective):
    try:
        born, day = date.fromisoformat(dob), date.fromisoformat(effective)
    except ValueError:
        return None
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day))


def gates(request, before):
    g = Gates()
    insured = before["policy"]["insured_email"]
    if request.requester_email and insured and norm(request.requester_email) != norm(insured):
        g.escalate, g.rule = f"sender {request.requester_email} is not the named insured ({insured})", "wrong_requester"
        return g
    for i, c in enumerate(request.changes):
        if c.type == "add_driver":
            age = age_on(c.dob, request.effective_date)
            if age is not None and age < 16:
                g.escalate, g.rule = f"{full_name(c.first, c.last)} is {age} on the effective date", "driver_under_16"
                return g
            if age is not None and age <= 20:
                g.notes.append(f"Youthful driver: {full_name(c.first, c.last)}")
            listed = [d for d in find_driver(before["drivers"], c.first, c.last) if d["dob"] == c.dob]
            if listed:
                g.skip.append(i)
        elif c.type in ("remove_driver", "name_correction"):
            first, last = (c.first, c.last) if c.type == "remove_driver" else (c.driver_first, c.driver_last)
            if len(find_driver(before["drivers"], first, last)) != 1:
                g.escalate, g.rule = f"driver {full_name(first, last)} is not on the policy exactly once", "target_not_found"
                return g
        elif c.type == "replace_vehicle":
            if len(find_vehicle(before["vehicles"], c)) != 1:
                old = c.old_vin or f"{c.old_year} {c.old_make} {c.old_model}"
                g.escalate, g.rule = f"vehicle {old} is not on the policy exactly once", "target_not_found"
                return g
    return g


def review_paths(request):
    paths = needs_review(request)
    for i, c in enumerate(request.changes):
        if c.type == "replace_vehicle" and "bill_of_sale" not in request.documents:
            path = "documents.bill_of_sale"
            if path not in paths:
                paths.append(path)
    return paths


def fill_from_policy(request, before):
    """Settle unsure fields the policy record can answer, before anyone is asked. Returns the paths it settled.

    The policy number and the sender's email confirm each other when the policy's insured email is the sender's.
    A driver or vehicle being removed, renamed or replaced is looked up with what intake read: when exactly one
    matches, its blank unsure fields are filled from the record and the others are settled if the record agrees.
    New values (an address, a new driver, a new VIN) are never filled in."""
    unsure = set(needs_review(request))
    settled = []
    sender = request.requester_email
    if request.policy_id and sender and norm(sender) == norm(before["policy"]["insured_email"]):
        settled += [p for p in ("policy_id", "requester_email") if p in unsure]
    for i, c in enumerate(request.changes):
        for name, value in target_fields(c, before).items():
            path = f"changes.{i}.{name}"
            if path not in unsure:
                continue
            if getattr(c, name) in ("", None):
                setattr(c, name, value)
            if norm(getattr(c, name)) == norm(value):
                settled.append(path)
    for path in settled:
        request.confidence[path] = 1.0
        if path in request.missing:
            request.missing.remove(path)
    return settled


def target_fields(c, before):
    """The record's fields for the one driver or vehicle a change targets; {} unless exactly one matches."""
    if c.type in ("remove_driver", "name_correction"):
        first, last = ("first", "last") if c.type == "remove_driver" else ("driver_first", "driver_last")
        given = getattr(c, first)
        found = find_driver(before["drivers"], given, getattr(c, last)) if given else []
        if len(found) != 1:
            return {}
        words, n = found[0]["name"].split(), len(given.split())
        return {first: " ".join(words[:n]), last: " ".join(words[n:])}
    if c.type == "replace_vehicle":
        found = find_vehicle(before["vehicles"], c)
        if len(found) != 1:
            return {}
        v = found[0]
        return {"old_vin": v["vin"], "old_year": int(v["year"]), "old_make": v["make"], "old_model": v["model"]}
    return {}


def split_jobs(request, paths, skip):
    """[(change indexes, ask_first)]. A top-level path (policy_id, effective_date, a document) blocks everything."""
    todo = [i for i in range(len(request.changes)) if i not in skip]
    if not paths:
        return [(todo, False)]
    paused = {int(p.split(".")[1]) for p in paths if p.startswith("changes.")}
    if any(not p.startswith("changes.") for p in paths) or paused >= set(todo):
        return [(todo, True)]
    clear = [i for i in todo if i not in paused]
    return [(clear, False), ([i for i in todo if i in paused], True)]


def set_path(request, path, value):
    """Write a human's answer into the request: "changes.1.dob" -> request.changes[1].dob."""
    parts = path.split(".")
    if parts[0] == "documents":
        request.documents[parts[1]] = str(value)
        return
    target = request
    for part in parts[:-1]:
        target = target[int(part)] if part.isdigit() else getattr(target, part)
    current = getattr(target, parts[-1])
    setattr(target, parts[-1], int(value) if isinstance(current, int) and not isinstance(current, bool) else value)


def load_sops():
    return "\n\n".join(p.read_text() for p in sorted(SOPS_DIR.glob("*.md")))


GATE_RULES = ("wrong_requester", "driver_under_16", "target_not_found")    # the escalations gates() can return


def escalation_rules():
    """Rule ids an escalation can cite: every SOP rule whose outcome is escalate_rule, plus the code gates."""
    ids = set(GATE_RULES)
    for path in SOPS_DIR.glob("*.md"):
        front = yaml.safe_load(path.read_text().split("---\n")[1])
        ids |= {rule["id"] for rule in front["rules"] if rule["outcome"] == "escalate_rule"}
    return ids


def manual_sections(request, before):
    try:
        from rules.retrieve import retrieve

        return retrieve(request, k=3, state=before["policy"]["garaging_state"] or None)
    except Exception:
        return []


DECIDE_TOOL = {
    "name": "decision",
    "description": "Your decision for this policy change request.",
    "input_schema": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["proceed", "escalate", "no_change"]},
            "reason": {"type": "string", "description": "One sentence."},
            "sop_rules": {"type": "array", "items": {"type": "string"}, "description": "SOP rule ids that apply"},
            "sections": {"type": "array", "items": {"type": "string"},
                         "description": "Manual section ids (e.g. §4.3) your decision rests on. Only ids shown to you."},
        },
        "required": ["action", "reason", "sop_rules", "sections"],
    },
}

DECIDE_SYSTEM = """You review auto policy change requests for Lone Star Mutual before anyone touches the policy.
Decide one of:
- proceed: the SOPs and manual allow the change as requested
- escalate: a rule says a person must handle it (the whole request stops, nothing is changed)
- no_change: everything requested is already true on the policy
The servicing manual overrides the SOPs where they disagree. Cite only manual section ids you were shown, and only
ones your decision actually rests on.
Don't escalate for: fields listed under "a human will fill these" (they get asked separately), effective date
windows and approval codes (PolicyDesk checks those), or anything listed under "already checked in code"."""
DECIDE_MAX_TOKENS = 4096    # adaptive thinking counts against this; 600 ran out on 5 of the 40 eval cases


def decide(request, before, g, paths, llm, trace):
    if g.escalate:
        trace.log("decide", f"code gate: {g.rule}", g.escalate, rules=[])
        return Decision("escalate", g.escalate, [g.rule])
    if len(g.skip) == len(request.changes):
        trace.log("decide", "code gate: already_listed", "every requested change is already on the policy")
        return Decision("no_change", "everything requested is already on the policy", ["already_listed"])

    sections = manual_sections(request, before)
    shown = "\n\n".join(f"{s['section_id']} {s['title']}\n{s['text']}" for s in sections) or "(none found)"
    policy = before["policy"]
    record = (f"Insured {policy['insured_name']} <{policy['insured_email']}>, garaging "
              f"{policy['garaging_street']}, {policy['garaging_city']}, {policy['garaging_state']} {policy['garaging_zip']}\n"
              f"Drivers: {'; '.join(f'{d['name']} ({d['dob']}, {d['relation']})' for d in before['drivers'])}\n"
              f"Vehicles: {'; '.join(f'{v['year']} {v['make']} {v['model']} {v['vin']}' for v in before['vehicles'])}")
    prompt = (f"REQUEST\n{request.model_dump_json(exclude={'confidence'}, indent=1)}\n\n"
              f"POLICY RECORD NOW\n{record}\n\n"
              f"A HUMAN WILL FILL THESE: {', '.join(paths) or 'none'}\n"
              f"ALREADY CHECKED IN CODE: requester is the named insured; driver ages; drivers/vehicles to remove or "
              f"replace exist on the policy{'; already listed: changes ' + str(g.skip) if g.skip else ''}\n\n"
              f"SERVICING MANUAL SECTIONS\n{shown}")
    system = f"{DECIDE_SYSTEM}\n\nSOPS\n{load_sops()}"    # static, so it sits in the cached prefix ahead of the case
    call = llm.complete(system, [{"role": "user", "content": prompt}], [DECIDE_TOOL], max_tokens=DECIDE_MAX_TOKENS)
    no_decision = {"action": "escalate", "reason": "model gave no decision", "sop_rules": ["no_decision"]}
    args = call.args if call.name == "decision" else no_decision
    known = {s["section_id"] for s in sections}
    cited = [s for s in args.get("sections", []) if s in known]
    decision = Decision(args.get("action", "escalate"), args.get("reason", ""), args.get("sop_rules", []), cited)
    trace.log("decide", f"{decision.action}: {', '.join(decision.sop_rules) or 'no SOP rule'}",
              f"{decision.reason} {call.usage_note()}", model=llm.model, tokens=call.tokens, cost=call.cost_usd,
              rules=cited)
    return decision


HOW = {
    "address": lambda c: f"Garaging address -> {c.street}, {c.city}, {c.state} {c.zip}. Address tab, the form whose "
                         f"button is Update Address (not the mailing one).",
    "mailing_address": lambda c: f"Mailing address -> {c.street}, {c.city}, {c.state} {c.zip}. Address tab, the form "
                                 f"whose button is Update Mailing Address. Leave the garaging address alone.",
    "add_driver": lambda c: f"Add driver {full_name(c.first, c.last, c.suffix)}: First Name {c.first}, Last Name "
                            f"{c.last}, Suffix {c.suffix or '(blank)'}, Date of Birth {c.dob}, License Number "
                            f"{c.license_no}, License State {c.license_state}, Relation {c.relation}. Drivers tab, "
                            f"Add Driver form.",
    "remove_driver": lambda c: f"Remove driver {full_name(c.first, c.last)}. Drivers tab, the Remove button in their row.",
    "name_correction": lambda c: f"Correct the name of {full_name(c.driver_first, c.driver_last)} to First Name "
                                 f"{c.new_first}, Last Name {c.new_last}, Suffix {c.new_suffix or '(blank)'}. Drivers "
                                 f"tab, Correct Name in their row, then Update Name.",
    "replace_vehicle": lambda c: f"Replace vehicle {c.old_vin or f'{c.old_year} {c.old_make} {c.old_model}'} with "
                                 f"New VIN {c.new_vin}, Year {c.year}, Make {c.make}, Model {c.model}; upload document "
                                 f"bill_of_sale into Bill of Sale. Vehicles tab, Replace in its row, then Replace Vehicle.",
}


def goal(request, changes, notes):
    lines = [
        f"Policy {request.policy_id}. You start on its page.",
        f"1. Click Start Policy Change. Effective Date {request.effective_date}. "
        f"Approval Code {request.approval_code or '(leave blank)'}. Description {'; '.join(notes) or '(leave blank)'}. "
        f"Then Continue.",
        "2. Stage each change, one form at a time:",
        *(f"   - {HOW[c.type](c)}" for c in changes),
        "3. Click Quote. It must list these changes and nothing else.",
        "4. Call bind. Never click Bind & Issue or Resolve yourself.",
        "Stage only what's listed. If something you staged is wrong, Cancel Policy Change and start again.",
    ]
    return "\n".join(lines)
