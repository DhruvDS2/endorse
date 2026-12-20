"""Endorse: the agent evals/run.py calls with --agent endorse (C7 run_case).

One case, start to finish:
  1. log in, open the policy, precheck it's the right one, read it (the "before" snapshot)
  2. planner: code gates + Claude's SOP/manual decision -> proceed, escalate or no_change
  3. for each job (usually one; two when a human has to fill a field first):
       browser loop: observe the page -> Claude picks one tool -> Playwright does it -> trace event
       until Claude calls bind, which code runs: check the Quote, press Bind & Issue, read back in a fresh
       session, diff against the prediction, then recover (done / close draft / retry once / escalate)
  4. return an Outcome

Claude never sees the password, can't press Bind & Issue or Resolve, and can't open another policy.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from contracts.agent import Outcome
from contracts.trace import TraceEvent

from agent import planner, recover, verify
from agent.models import Claude

MAX_STEPS = 40
COMMIT_BUTTONS = ("Bind & Issue", "Resolve")


class Trace:
    def __init__(self, case_id, path):
        self.case_id = case_id
        self.step = 0
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.file = Path(path).open("w")

    def log(self, kind, summary, output="", ok=True, model="", tokens=0, cost=0.0, rules=()):
        self.step += 1
        event = TraceEvent(case_id=self.case_id, step=self.step, ts=datetime.now(timezone.utc).isoformat(), kind=kind,
                           model=model, input_summary=summary[:300], output=str(output)[:2000], tokens=tokens,
                           cost_usd=round(cost, 6), ok=ok, rules=list(rules))
        self.file.write(event.model_dump_json() + "\n")
        self.file.flush()

    def close(self):
        self.file.close()


# ---------- seeing the page ----------

OBSERVE_JS = """() => {
  const shown = el => { const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  document.querySelectorAll('[data-ref]').forEach(el => el.removeAttribute('data-ref'));
  const out = []; let n = 0;
  for (const el of document.querySelectorAll('a[href], input, select, textarea, button')) {
    if (el.type === 'hidden' || !shown(el)) continue;
    const ref = 'e' + (++n); el.setAttribute('data-ref', ref);
    const tag = el.tagName.toLowerCase();
    const role = tag === 'a' ? 'link' : tag === 'select' ? 'select' : el.type === 'file' ? 'file'
      : (tag === 'button' || ['submit', 'button'].includes(el.type)) ? 'button' : 'textbox';
    const name = role === 'link' ? el.innerText : role === 'button' ? (el.value || el.innerText)
      : (el.labels && el.labels[0] ? el.labels[0].innerText : el.name);
    const item = {ref, role, name: name.trim(), href: el.getAttribute('href') || ''};
    if (role === 'textbox' || role === 'select') item.value = el.value;
    if (role === 'select') item.options = [...el.options].map(o => o.value);
    const form = el.closest('form'), submit = form && form.querySelector('input[type=submit]');
    if (submit && role !== 'button') item.form = submit.value;
    const row = el.closest('tr');
    if (role === 'button' && row && row.cells.length > 1) item.row = row.cells[0].innerText.trim();
    out.push(item);
  }
  const text = document.body.innerText.split('\\n').map(s => s.trim()).filter(Boolean).join('\\n');
  return {elements: out, text};
}"""


def observe(page):
    """The page as text: URL, visible text, and every control with a ref the model can use."""
    seen = page.evaluate(OBSERVE_JS)
    lines = []
    for e in seen["elements"]:
        line = f'[{e["ref"]}] {e["role"]} "{e["name"]}"'
        if "value" in e:
            line += f' = "{e["value"]}"'
        if e.get("options"):
            line += f' options: {"|".join(e["options"])}'
        if e.get("form"):
            line += f'  (form: {e["form"]})'
        if e.get("row"):
            line += f'  (row: {e["row"]})'
        lines.append(line)
    path = page.url.split("//", 1)[-1].split("/", 1)[-1]
    text = seen["text"].replace("© 2004 PolicyDesk Systems Inc. Best viewed with Internet Explorer 6.0 at 800x600.", "")
    return f"URL: /{path}\n\nPAGE TEXT:\n{text[:3000]}\n\nCONTROLS:\n" + "\n".join(lines), seen["elements"]


# ---------- acting on it ----------

def act(page, call, elements, policy_id, documents):
    """Do one tool call. Returns a short result string for the model and the trace."""
    by_ref = {e["ref"]: e for e in elements}

    def target(ref):
        if ref not in by_ref:
            raise ValueError(f"no control {ref} on this page")
        return page.locator(f'[data-ref="{ref}"]')

    args = call.args
    if call.name == "click":
        e = by_ref.get(args.get("ref"), {})
        if e.get("name") in COMMIT_BUTTONS:
            return f"refused: don't click {e['name']}, call bind"
        if "/policy/" in e.get("href", "") and f"/policy/{policy_id}" not in e["href"]:
            return f"refused: {e['href']} is another policy"
        target(args["ref"]).click()
        page.wait_for_load_state()
        return f'clicked {e.get("role")} "{e.get("name")}"'
    if call.name == "fill":
        for field in args.get("fields", []):
            target(field["ref"]).fill(str(field["value"]))
        return f"filled {len(args.get('fields', []))} field(s)"
    if call.name == "select":
        target(args["ref"]).select_option(args["value"])
        return f"selected {args['value']}"
    if call.name == "upload":
        name = args.get("document", "")
        if name not in documents:
            return f"refused: no document {name!r}; have {', '.join(documents) or 'none'}"
        path = Path(documents[name])
        path = path if path.is_absolute() else planner.ROOT / path
        target(args["ref"]).set_input_files(str(path))
        return f"attached {path.name}"
    return f"unknown tool {call.name}"


def tool(name, description, properties=None, required=()):
    return {"name": name, "description": description,
            "input_schema": {"type": "object", "properties": properties or {}, "required": list(required)}}


REF = {"type": "string", "description": "a control ref like e12"}
TOOLS = [
    tool("click", "Click a link or button.", {"ref": REF}, ["ref"]),
    tool("fill", "Type into one or more text fields (replaces what's there).",
         {"fields": {"type": "array", "items": {"type": "object", "properties": {"ref": REF, "value": {"type": "string"}},
                                                 "required": ["ref", "value"]}}}, ["fields"]),
    tool("select", "Pick an option in a dropdown.", {"ref": REF, "value": {"type": "string"}}, ["ref", "value"]),
    tool("upload", "Attach one of the case's documents to a file field.",
         {"ref": REF, "document": {"type": "string", "description": "document name, e.g. bill_of_sale"}},
         ["ref", "document"]),
    tool("bind", "On the Policy Change Quote page, once it shows exactly the staged changes: code presses "
                 "Bind & Issue and checks the record."),
    tool("escalate", "Stop and hand the case to a person. Use only when the goal can't be done.",
         {"reason": {"type": "string"}}, ["reason"]),
]

SYSTEM = """You operate PolicyDesk 2004, an old insurance admin panel, for Lone Star Mutual's servicing team.
Each turn you get the page as text and a list of controls with refs. Call exactly one tool per turn.
Follow the goal exactly. Fill a whole form with one fill call, then click its button.
Values must be exactly what the goal says (dates are YYYY-MM-DD, states are 2 letters).
If the page shows an ERR message, read it and fix the cause; don't repeat the same action blindly."""


# ---------- one case ----------

class Run:
    def __init__(self, request, panel, llm, trace, ask_human, browser):
        self.request, self.panel, self.llm, self.trace = request, panel, llm, trace
        self.ask_human, self.browser = ask_human, browser
        self.context, self.page = None, None
        self.asked = []
        self.bound = []
        self.committed = set()      # idempotency keys whose write was verified

    def outcome(self, status, reason):
        return Outcome(status=status, reason=reason, review_fields=self.asked)

    def escalate(self, reason):
        self.trace.log("escalate", reason[:300], reason)
        return self.outcome("escalated", reason)

    def go(self):
        request = self.request
        if not request.policy_id:
            return self.escalate("no policy number to work on")
        self.context, self.page = recover.open_session(self.browser, self.panel)
        self.trace.log("act", "log in", "PolicyDesk session open")
        problem = self.open_policy()
        if problem:
            return self.escalate(problem)
        before = verify.read_policy(self.page, self.panel.base_url, request.policy_id, self.trace)
        self.trace.log("observe", "read policy (before)", json.dumps(before)[:2000])

        gates = planner.gates(request, before)
        paths = planner.review_paths(request)
        decision = planner.decide(request, before, gates, paths, self.llm, self.trace)
        if decision.action == "escalate":
            return self.escalate(f"{', '.join(decision.sop_rules)}: {decision.reason}")
        if decision.action == "no_change":
            self.trace.log("done", "no change needed", decision.reason)
            return self.outcome("done", f"no change: {decision.reason}")

        for job, (indexes, ask_first) in enumerate(planner.split_jobs(request, paths, gates.skip), start=1):
            if ask_first:
                self.trace.log("escalate", f"pause: ask a human for {', '.join(paths)}", ok=True)
                answers = self.ask_human(paths)
                self.asked += paths
                self.trace.log("observe", "human answered", json.dumps(answers))
                for path, value in answers.items():
                    planner.set_path(request, path, value)
                gates = planner.gates(request, before)
                if gates.escalate:
                    return self.escalate(f"{gates.rule}: {gates.escalate}")
                indexes = [i for i in indexes if i not in gates.skip]
            if not indexes:
                continue
            changes = [request.changes[i] for i in indexes]
            result = self.job(job, changes, before, gates.notes)
            if isinstance(result, Outcome):
                return result
            before = result

        summary = ", ".join(f"{e} {s}" for e, s in self.bound) or "nothing to bind"
        self.trace.log("done", "all jobs verified", summary)
        return self.outcome("done", summary)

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
        self.trace.log("verify", "precheck: right policy open", problem or policy_id, ok=not problem)
        return problem

    def job(self, job, changes, before, notes):
        """Run one endorsement. Returns the new 'before' snapshot, or an Outcome to stop with."""
        request = self.request
        predicted = verify.predict(before, changes)
        intents = verify.write_intents(request.case_id, job, request.policy_id, changes, predicted)
        keys = {i.idem_key for i in intents}
        if keys <= self.committed:
            return before
        goal = planner.goal(request, changes, notes)
        self.trace.log("decide", f"job {job}: {', '.join(c.type for c in changes)}", goal)

        for attempt in range(recover.MAX_RETRIES + 1):
            if attempt:
                after = verify.read_back(self.browser, self.panel, request.policy_id, self.trace)
                result = verify.diff(before, after, intents, request.effective_date, pending=False)
                if result.status == "verified":
                    self.committed |= keys
                    return after
            bind = self.browse(goal, changes)
            if isinstance(bind, Outcome):
                return bind
            status, pending, page_said = bind
            after = verify.read_back(self.browser, self.panel, request.policy_id, self.trace)
            result = verify.diff(before, after, intents, request.effective_date, pending)
            self.trace.log("verify", f"read-back: {result.status}", json.dumps(result.diff)[:2000],
                           ok=result.status == "verified")
            step = recover.after_bind(result, page_said)
            if step == "escalate":
                return self.escalate(f"write landed but doesn't match: {json.dumps(result.diff)[:500]}")
            if step == "retry":
                self.trace.log("recover", "nothing landed: running the job again",
                               "false_success" if page_said == "bound" else page_said)
                recover.cancel_draft(self.page, self.panel, request.policy_id, self.trace, "before running the job again")
                continue
            if step == "cancel_draft":
                recover.cancel_draft(self.page, self.panel, request.policy_id, self.trace,
                                     "false_fail: the write landed, so Bind & Issue is not pressed again")
            new = [e for e in after["endorsements"] if e["id"] not in {b["id"] for b in before["endorsements"]}]
            self.bound += [(e["id"], e["status"]) for e in new]
            self.committed |= keys
            return after
        return self.escalate("write still hasn't landed after a retry")

    def browse(self, goal, changes):
        """The model drives until it calls bind. Returns (status, pending, page_said) or an Outcome."""
        page, request = self.page, self.request
        log = []            # last few actions, so the model knows what it already did
        note = ""
        for step in range(MAX_STEPS):
            if recover.logged_out(page):
                recover.relogin(page, self.panel, request.policy_id, self.trace)
                note = "Your session expired and PolicyDesk dropped the staged changes. Start the policy change again."
                log.clear()
            recover.dismiss_popup(page, self.trace)
            text = page.inner_text("body")
            if "ERR 0x31" in text or "ERR 0x32" in text:
                rule = "effective_over_30_days_ahead" if "ERR 0x31" in text else "backdated_without_approval"
                self.cancel_open_draft()
                return self.escalate(f"{rule}: PolicyDesk refused the effective date "
                                     f"{request.effective_date} ({'0x31' if '0x31' in text else '0x32'})")
            seen, elements = observe(page)
            done = "\n".join(log[-8:]) or "(nothing yet)"
            content = f"GOAL\n{goal}\n\nDONE SO FAR\n{done}\n\n{note}\n\nPAGE\n{seen}"
            call = self.llm.complete(SYSTEM, [{"role": "user", "content": content}], TOOLS)
            summary = f"{call.name} {json.dumps(call.args)}"
            self.trace.log("decide", summary, call.text, model=self.llm.model, tokens=call.tokens, cost=call.cost_usd)
            note = ""

            if call.name == "escalate":
                self.cancel_open_draft()
                return self.escalate(call.args.get("reason", "model escalated"))
            if call.name == "bind":
                bind = self.bind(changes)
                if isinstance(bind, str):
                    note = f"bind refused: {bind}"
                    log.append(f"bind -> refused: {bind}")
                    continue
                return bind
            try:
                result = act(page, call, elements, request.policy_id, request.documents)
                ok = not result.startswith(("refused", "unknown"))
            except (PlaywrightError, ValueError, KeyError) as exc:
                result, ok = f"failed: {str(exc).splitlines()[0][:200]}", False
            self.trace.log("act", summary, result, ok=ok)
            log.append(f"{summary} -> {result}")
        self.cancel_open_draft()
        return self.escalate(f"gave up after {MAX_STEPS} steps")

    def bind(self, changes):
        """Code commits: check the Quote, press Bind & Issue (and Resolve if asked), report what the page said.
        Returns a refusal string, or (status, pending, page_said)."""
        page, request = self.page, self.request
        problems, pending = verify.check_quote(page, request.policy_id, changes, request.effective_date)
        if problems:
            self.trace.log("verify", "quote check failed", "; ".join(problems), ok=False)
            return "; ".join(problems)
        self.trace.log("verify", "quote check passed", "UW referral" if pending else "bind as quoted")
        page.get_by_role("button", name="Bind & Issue", exact=True).click()
        page.wait_for_load_state()
        recover.dismiss_popup(page, self.trace)
        if page.get_by_role("heading", name="Out-of-Sequence Conflict").count():
            self.trace.log("act", "out-of-sequence: Resolve", "re-rates the later endorsements")
            page.get_by_role("button", name="Resolve", exact=True).click()
            page.wait_for_load_state()
        text = page.inner_text("body")
        page_said = ("logged_out" if recover.logged_out(page) else "bound" if "Policy Change (" in text
                     else "error")
        self.trace.log("act", "Bind & Issue", f"page said: {page_said}")
        return "bound", pending, page_said

    def cancel_open_draft(self):
        try:
            recover.cancel_draft(self.page, self.panel, self.request.policy_id, self.trace, "stopping")
        except PlaywrightError:
            pass


def run_case(request, panel, model, trace_path, ask_human, llm=None):
    request = request.model_copy(deep=True)
    llm = llm or Claude(model)
    trace = Trace(request.case_id, trace_path)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                return Run(request, panel, llm, trace, ask_human, browser).go()
            finally:
                browser.close()
    except Exception as exc:
        trace.log("done", "crashed", f"{type(exc).__name__}: {exc}", ok=False)
        return Outcome(status="error", reason=f"{type(exc).__name__}: {str(exc).splitlines()[0][:200]}")
    finally:
        trace.close()
