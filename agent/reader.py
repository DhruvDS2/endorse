"""Reader: works out what needs to change. It reads, it never edits.

Input is the ChangeRequest intake parsed from the email and attachments (policy number, approval code, new address,
driver, bill of sale...). The Reader opens the policy in PolicyDesk, records the old fields, checks the rules
(planner gates + Claude's SOP/manual decision) and hands Endorse a Plan: old fields -> expected new fields.
"""
from dataclasses import dataclass, field

from agent import planner, verify


@dataclass
class Plan:
    action: str                     # proceed | escalate | no_change
    reason: str = ""
    before: dict = field(default_factory=dict)      # old fields, as PolicyDesk showed them
    gates: planner.Gates = field(default_factory=planner.Gates)
    review_paths: list = field(default_factory=list)  # fields a human must fill first
    rules: list = field(default_factory=list)         # rule ids behind the decision (all the Judge is told)


class Reader:
    """Sub-agent 1."""

    def __init__(self, page, panel, request, llm, trace):
        self.page, self.panel, self.request, self.llm, self.trace = page, panel, request, llm, trace

    def read(self):
        request = self.request
        if not request.policy_id:
            found = self.find_by_sender()
            self.trace.log("observe", "reader: no policy number, searched the sender's email", ", ".join(found) or "none")
            if len(found) != 1:
                return Plan("escalate", "no policy number to work on")
            request.policy_id = found[0]
        problem = self.open_policy()
        if problem:
            return Plan("escalate", problem)
        before = verify.read_policy(self.page, self.panel.base_url, request.policy_id, self.trace)
        self.trace.log("observe", "reader: old fields", summarize(before))
        settled = planner.fill_from_policy(request, before)
        if settled:
            self.trace.log("observe", "reader: settled from the policy record", ", ".join(settled))

        gates = planner.gates(request, before)
        paths = planner.review_paths(request)
        decision = planner.decide(request, before, gates, paths, self.llm, self.trace)
        reason = decision.reason
        if decision.action == "escalate" and decision.sop_rules:
            reason = f"{', '.join(decision.sop_rules)}: {reason}"
        plan = Plan(decision.action, reason, before, gates, paths, decision.sop_rules)
        if plan.action == "proceed":
            todo = [c for i, c in enumerate(request.changes) if i not in gates.skip]
            after = verify.predict(before, todo)
            self.trace.log("decide", "reader: plan (old -> new)", changes_text(before, after))
        return plan

    def open_policy(self):
        """Search, open the policy from the results, precheck the page. '' if fine."""
        page, policy_id = self.page, self.request.policy_id
        page.get_by_label("Search", exact=True).fill(policy_id)
        page.get_by_role("button", name="Search", exact=True).click()
        page.wait_for_load_state()
        link = page.get_by_role("link", name=policy_id, exact=True)
        if not link.count():
            return f"policy {policy_id} not found in PolicyDesk"
        link.first.click()
        page.wait_for_load_state()
        problem = verify.precheck(page, policy_id)
        self.trace.log("verify", "reader: precheck right policy", problem or policy_id, ok=not problem)
        return problem

    def find_by_sender(self):
        """Policy numbers PolicyDesk's search lists for the sender's email. The wrong_requester gate still checks
        the insured email matches exactly once the policy is open."""
        email = self.request.requester_email
        if not email:
            return []
        page = self.page
        page.get_by_label("Search", exact=True).fill(email)
        page.get_by_role("button", name="Search", exact=True).click()
        page.wait_for_load_state()
        return [row[0] for row in verify.table_with(page, ["Policy #", "Insured"])]


def summarize(state):
    p = state["policy"]
    return (f"garaging {p['garaging_street']}, {p['garaging_city']} {p['garaging_state']} {p['garaging_zip']}; "
            f"drivers {', '.join(d['name'] for d in state['drivers'])}; "
            f"vehicles {', '.join(v['vin'] for v in state['vehicles'])}; endorsements {len(state['endorsements'])}")


def changes_text(before, after):
    """Field-by-field old -> new, the form the review UI and the Judge read."""
    lines = [f"{k}: {before['policy'][k]!r} -> {after['policy'][k]!r}"
             for k in verify.POLICY_KEYS if before["policy"][k] != after["policy"][k]]
    for table, key in (("drivers", "name"), ("vehicles", "vin")):
        old = {row[key] for row in before[table]}
        new = {row[key] for row in after[table]}
        lines += [f"{table}: + {x}" for x in sorted(new - old)] + [f"{table}: - {x}" for x in sorted(old - new)]
    return "\n".join(lines) or "(no field changes)"
