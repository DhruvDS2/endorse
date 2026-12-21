"""Endorse: the agent evals/run.py calls with --agent endorse (C7 run_case). It's the boss; it doesn't read or type.

  Reader  (sub-agent 1)  request + PolicyDesk -> old fields, rules decision, plan (old -> new)
  Writer  (sub-agent 2)  plan -> staged change -> Bind & Issue
  Endorse (this file)    grades every Writer attempt: fresh read-back vs the plan, then recover
                         (done / close the leftover draft / retry once / escalate)
  Judge                  audits Endorse's final answer with its own login and its own reading

Claude never sees the password, can't press Bind & Issue or Resolve, and can't open another policy.
"""
import json

from playwright.sync_api import sync_playwright

from contracts.agent import Outcome

from agent import planner, recover, verify
from agent.judge import Judge
from agent.models import Claude
from agent.reader import Reader
from agent.trace import Trace
from agent.writer import Writer


class Endorse:
    def __init__(self, request, panel, llm, trace, ask_human, browser):
        self.request, self.panel, self.llm, self.trace = request, panel, llm, trace
        self.ask_human, self.browser = ask_human, browser
        self.asked, self.bound = [], []
        self.committed = set()      # idempotency keys whose write was verified

    def run(self):
        _, self.page = recover.open_session(self.browser, self.panel)
        self.trace.log("act", "log in", "PolicyDesk session open")
        plan = Reader(self.page, self.panel, self.request, self.llm, self.trace).read()
        if plan.action == "escalate":
            return self.finish("escalated", plan.reason, plan.before, plan.rules)
        if plan.action == "no_change":
            return self.finish("done", f"no change: {plan.reason}", plan.before)

        writer = Writer(self.page, self.panel, self.request, self.llm, self.trace)
        before, gates = plan.before, plan.gates
        for job, (indexes, ask_first) in enumerate(planner.split_jobs(self.request, plan.review_paths, gates.skip), 1):
            if ask_first:
                gates = self.ask(plan.review_paths, plan.before)
                if gates.escalate:
                    return self.finish("escalated", f"{gates.rule}: {gates.escalate}", plan.before, [gates.rule])
                indexes = [i for i in indexes if i not in gates.skip]
            if not indexes:
                continue
            result = self.endorse(job, writer, [self.request.changes[i] for i in indexes], before, gates.notes)
            if isinstance(result, tuple):
                reason, rules = result
                return self.finish("escalated", reason, plan.before, rules)
            before = result
        summary = ", ".join(f"{e} {s}" for e, s in self.bound) or "nothing to bind"
        return self.finish("done", summary, plan.before)

    def ask(self, paths, before):
        self.trace.log("escalate", f"pause: ask a human for {', '.join(paths)}")
        answers = self.ask_human(paths)
        self.asked += paths
        self.trace.log("observe", "human answered", json.dumps(answers))
        for path, value in answers.items():
            planner.set_path(self.request, path, value)
        return planner.gates(self.request, before)

    def endorse(self, job, writer, changes, before, notes):
        """One endorsement: the Writer tries, Endorse grades. Returns the new state, or (reason, rule ids) to escalate."""
        request = self.request
        predicted = verify.predict(before, changes)
        intents = verify.write_intents(request.case_id, job, request.policy_id, changes, predicted)
        keys = {i.idem_key for i in intents}
        if keys <= self.committed:
            return before
        goal = planner.goal(request, changes, notes)
        self.trace.log("decide", f"endorse: job {job} to writer ({', '.join(c.type for c in changes)})", goal)

        for attempt in range(recover.MAX_RETRIES + 1):
            if attempt:
                after = verify.read_back(self.browser, self.panel, request.policy_id, self.trace)
                if verify.diff(before, after, intents, request.effective_date, pending=False).status == "verified":
                    self.committed |= keys
                    return after
            attempt_result = writer.write(goal, changes)
            if attempt_result[0] == "stopped":
                return attempt_result[1:]
            _, pending, page_said = attempt_result
            after = verify.read_back(self.browser, self.panel, request.policy_id, self.trace)
            grade = verify.diff(before, after, intents, request.effective_date, pending)
            self.trace.log("verify", f"endorse grades writer: {grade.status}", json.dumps(grade.diff)[:2000],
                           ok=grade.status == "verified")
            step = recover.after_bind(grade, page_said)
            if step == "escalate":
                return f"write landed but doesn't match: {json.dumps(grade.diff)[:500]}", []
            if step == "retry":
                self.trace.log("recover", "nothing landed: writer tries again",
                               "false_success" if page_said == "bound" else page_said)
                recover.cancel_draft(self.page, self.panel, request.policy_id, self.trace, "before the retry")
                continue
            if step == "cancel_draft":
                recover.cancel_draft(self.page, self.panel, request.policy_id, self.trace,
                                     "false_fail: the write landed, so Bind & Issue is not pressed again")
            new = [e for e in after["endorsements"] if e["id"] not in {b["id"] for b in before["endorsements"]}]
            self.bound += [(e["id"], e["status"]) for e in new]
            self.committed |= keys
            return after
        return "write still hasn't landed after a retry", []

    def finish(self, status, reason, before, rules=()):
        """Endorse's answer goes to the Judge before it's returned. A FAIL sends the case to a human.
        For an escalation the Judge gets the rule ids Endorse cited, never the reasoning behind them."""
        kind = "escalate" if status == "escalated" else "done"
        self.trace.log(kind, f"endorse: {status}", reason)
        if before:
            verdict = Judge(self.browser, self.panel, self.llm, self.trace).audit(
                self.request, before, status, [e for e, _ in self.bound], list(rules))
            if verdict.result == "FAIL":
                status, reason = "escalated", f"judge FAIL: {verdict.reason} (endorse said: {reason})"
            elif verdict.result == "UNSURE":
                reason += f" (judge unsure: {verdict.reason})"
        return Outcome(status=status, reason=reason, review_fields=self.asked)


def run_case(request, panel, model, trace_path, ask_human, llm=None):
    request = request.model_copy(deep=True)
    llm = llm or Claude(model)
    trace = Trace(request.case_id, trace_path)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                return Endorse(request, panel, llm, trace, ask_human, browser).run()
            finally:
                browser.close()
    except Exception as exc:
        trace.log("done", "crashed", f"{type(exc).__name__}: {exc}", ok=False)
        return Outcome(status="error", reason=f"{type(exc).__name__}: {str(exc).splitlines()[0][:200]}")
    finally:
        trace.close()
