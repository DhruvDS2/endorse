"""Judge: audits Endorse's final answer, independently.

It sees only the request (with any human answers), the old fields, and Endorse's claim (done / escalated, which
endorsements). It never sees Endorse's, the Reader's or the Writer's reasoning, and it never reuses their readings
of the new state: it logs in with its own session and reads the policy itself.

Exact checks are code (every requested change present, nothing else changed, no duplicates, endorsements real).
Claude is only asked when a field differs in a way code can't settle (is "Larkspur Lane" the same as "Larkspur Ln"?).
Verdict: PASS, FAIL (Endorse is wrong: the case goes to a human) or UNSURE (Endorse is probably right; flag it).
"""
from dataclasses import dataclass, field

from agent import verify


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

    def audit(self, request, before, status, bound_ids):
        after = verify.read_back(self.browser, self.panel, request.policy_id, self.trace)
        if after is None:
            return self.verdict("UNSURE", "judge couldn't read the policy back")
        new = [e for e in after["endorsements"] if e["id"] not in {b["id"] for b in before["endorsements"]}]

        if status != "done" or not bound_ids:
            if verify.unchanged(before, after):
                return self.verdict("PASS", f"Endorse said {status} with no write, and the policy is unchanged")
            return self.verdict("FAIL", f"Endorse said {status} with no write, but the policy changed",
                                {"new_endorsements": new})

        claimed = set(bound_ids)
        if {e["id"] for e in new} != claimed:
            return self.verdict("FAIL", "endorsements on the policy don't match Endorse's claim",
                                {"claimed": sorted(claimed), "found": [e["id"] for e in new]})
        bad = [e for e in new if e["effective_date"] != request.effective_date]
        if bad:
            return self.verdict("FAIL", "an endorsement has the wrong effective date", {"endorsements": bad})

        pending = all(e["status"] == "PENDING UW" for e in new)
        todo = [c for c in request.changes if not already_true(c, before)]
        predicted = verify.predict(before, todo)
        intents = verify.write_intents(request.case_id, 0, request.policy_id, todo, predicted)
        result = verify.diff(before, after, intents, request.effective_date, pending)
        problems = {k: v for k, v in result.diff.items() if k != "endorsements"}
        if not problems:
            return self.verdict("PASS", "every requested change is on the policy, nothing else changed, no duplicates")

        fuzzy = {k: v for k, v in problems.items() if k in verify.POLICY_KEYS}
        if fuzzy and len(fuzzy) == len(problems) and self.all_same(fuzzy):
            return self.verdict("UNSURE", "values are written differently but mean the same thing", problems)
        return self.verdict("FAIL", "the policy doesn't match the request", problems)

    def all_same(self, fuzzy):
        lines = "\n".join(f"{k}: wanted {v['want']!r}, policy shows {v['got']!r}" for k, v in fuzzy.items())
        call = self.llm.complete(
            "You check insurance records. For each field, say whether the two values are the same real-world "
            "value written differently (abbreviation, case, punctuation). Different numbers or names are never the same.",
            [{"role": "user", "content": lines}], [SAME_TOOL], max_tokens=300)
        self.trace.log("verify", "judge: asked Claude about formatting", lines, model=self.llm.model,
                       tokens=call.tokens, cost=call.cost_usd)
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
