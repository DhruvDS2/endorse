"""Judge: audits Endorse's final answer, independently.

It sees only the request (with any human answers), the old fields, and Endorse's claim (done / escalated, which
endorsements, the rule ids an escalation cites). It never sees Endorse's, the Reader's or the Writer's reasoning, and
it never reuses their readings of the new state: it logs in with its own session and reads the policy itself.

Exact checks are code (every requested change present, nothing else changed, no duplicates, endorsements real).
Claude is only asked when a field differs in a way code can't settle (is "Larkspur Lane" the same as "Larkspur Ln"?).
Verdict: PASS, FAIL (Endorse is wrong: the case goes to a human) or UNSURE (Endorse is probably right; flag it).
"""
from dataclasses import dataclass, field

from agent import planner, verify


@dataclass
class Verdict:
    result: str                 # PASS | FAIL | UNSURE
    reason: str = ""
    problems: dict = field(default_factory=dict)


SAME_TOOL = {
    "name": "same_value",
    "description": "Whether each pair is the same real-world value written differently.",
    "input_schema": {
        "type": "object",
        "properties": {"answers": {"type": "array", "items": {"type": "object", "properties": {
            "field": {"type": "string"}, "same": {"type": "boolean"}}, "required": ["field", "same"]}}},
        "required": ["answers"],
    },
}


class Judge:
    def __init__(self, browser, panel, llm, trace):
        self.browser, self.panel, self.llm, self.trace = browser, panel, llm, trace

    def audit(self, request, before, status, bound_ids, rules=()):
        """`rules` are the rule ids Endorse cited for an escalation: ids only, never its reasons."""
        after = verify.read_back(self.browser, self.panel, request.policy_id, self.trace)
        if after is None:
            return self.verdict("UNSURE", "judge couldn't read the policy back")
        new = [e for e in after["endorsements"] if e["id"] not in {b["id"] for b in before["endorsements"]}]

        if status != "done" or not bound_ids:
            if not verify.unchanged(before, after):
                return self.verdict("FAIL", f"Endorse said {status} with no write, but the policy changed",
                                    {"new_endorsements": new})
            if status == "escalated":
                doubt = escalation_doubt(request, after, rules)
                if doubt:
                    return self.verdict("UNSURE", doubt, {"rules": list(rules)})
                return self.verdict("PASS", f"Endorse escalated ({', '.join(rules)}) and the policy is unchanged")
            problems = mismatch(request, before, after, pending=False)
            if not problems:
                return self.verdict("PASS", "Endorse said done with no write, and everything asked was already true")
            return self.settle(problems, "Endorse said done with no write, but the request isn't on the policy")

        claimed = set(bound_ids)
        if {e["id"] for e in new} != claimed:
            return self.verdict("FAIL", "endorsements on the policy don't match Endorse's claim",
                                {"claimed": sorted(claimed), "found": [e["id"] for e in new]})
        bad = [e for e in new if e["effective_date"] != request.effective_date]
        if bad:
            return self.verdict("FAIL", "an endorsement has the wrong effective date", {"endorsements": bad})

        pending = all(e["status"] == "PENDING UW" for e in new)
        problems = mismatch(request, before, after, pending)
        if not problems:
            allowed = endorsements_allowed(request, before)
            if len(new) > allowed:
                return self.verdict("UNSURE", f"{len(new)} new endorsements for one request, expected {allowed}",
                                    {"endorsements": [e["id"] for e in new]})
            return self.verdict("PASS", "every requested change is on the policy, nothing else changed, no duplicates")
        return self.settle(problems, "the policy doesn't match the request")

    def settle(self, problems, reason):
        """Differences that are only formatting ("Lane" vs "Ln") make it UNSURE; anything else is a FAIL."""
        fuzzy = {k: v for k, v in problems.items() if k in verify.POLICY_KEYS}
        if fuzzy and len(fuzzy) == len(problems) and self.all_same(fuzzy):
            return self.verdict("UNSURE", "values are written differently but mean the same thing", problems)
        return self.verdict("FAIL", reason, problems)

    def all_same(self, fuzzy):
        lines = "\n".join(f"{k}: wanted {v['want']!r}, policy shows {v['got']!r}" for k, v in fuzzy.items())
        call = self.llm.complete(
            "You check insurance records. For each field, say whether the two values are the same real-world "
            "value written differently (abbreviation, case, punctuation). Different numbers or names are never the same.",
            [{"role": "user", "content": lines}], [SAME_TOOL], max_tokens=2048)
        self.trace.log("verify", "judge: asked Claude about formatting", f"{lines}\n{call.usage_note()}",
                       model=self.llm.model, tokens=call.tokens, cost=call.cost_usd)
        answers = call.args.get("answers", []) if call.name == "same_value" else []
        return bool(answers) and all(a.get("same") for a in answers) and len(answers) == len(fuzzy)

    def verdict(self, result, reason, problems=None):
        v = Verdict(result, reason, problems or {})
        self.trace.log("verify", f"judge: {result}", f"{reason} {problems or ''}"[:2000], ok=result != "FAIL")
        return v


def already_true(c, before):
    """A requested add that's already on the policy (same name and DOB) is expected to change nothing."""
    if c.type != "add_driver":
        return False
    return any(d["dob"] == c.dob for d in verify.find_driver(before["drivers"], c.first, c.last))


def mismatch(request, before, after, pending):
    """How the policy differs from the old fields plus every requested change not already true (endorsement counts
    are checked separately)."""
    todo = [c for c in request.changes if not already_true(c, before)]
    predicted = verify.predict(before, todo)
    intents = verify.write_intents(request.case_id, 0, request.policy_id, todo, predicted)
    result = verify.diff(before, after, intents, request.effective_date, pending)
    return {k: v for k, v in result.diff.items() if k != "endorsements"}


def escalation_doubt(request, after, rules):
    """Why the Judge doubts an escalation ('' if it doesn't). It knows only the rule ids Endorse cited, and re-checks
    the code-gate ones it can settle from the request and its own read-back."""
    known = [r for r in rules if r in planner.escalation_rules()]
    if not known:
        return f"the escalation cites no escalation rule ({', '.join(rules) or 'none'})"
    sender, insured = verify.norm(request.requester_email), verify.norm(after["policy"]["insured_email"])
    if "wrong_requester" in known and sender == insured:
        return "wrong_requester, but the judge reads the sender as the named insured"
    if "target_not_found" in known and all(found_once(c, after) for c in request.changes):
        return "target_not_found, but every driver and vehicle the request names is on the policy exactly once"
    ages = [planner.age_on(c.dob, request.effective_date) for c in request.changes if c.type == "add_driver"]
    # An age it can't work out (no DOB, or no effective date yet) is no evidence against the escalation.
    if "driver_under_16" in known and all(age is not None and age >= 16 for age in ages):
        return "driver_under_16, but no driver being added is under 16 on the effective date"
    return ""


def found_once(c, state):
    """The driver or vehicle a change targets is on the policy exactly once (true for changes with no target)."""
    if c.type in ("remove_driver", "name_correction"):
        first, last = (c.first, c.last) if c.type == "remove_driver" else (c.driver_first, c.driver_last)
        return len(verify.find_driver(state["drivers"], first, last)) == 1
    if c.type == "replace_vehicle":
        return len(verify.find_vehicle(state["vehicles"], c)) == 1
    return True


def endorsements_allowed(request, before):
    """One endorsement per request, or two when some of the changes (not all) needed an answer the policy record
    can't give: Endorse binds the clear ones first (planner.split_jobs). Worked out from the request and the old
    fields, not from what Endorse says it asked."""
    probe = request.model_copy(deep=True)
    planner.fill_from_policy(probe, before)
    skip = [i for i, c in enumerate(request.changes) if already_true(c, before)]
    return sum(1 for indexes, _ in planner.split_jobs(probe, planner.review_paths(probe), skip) if indexes)
