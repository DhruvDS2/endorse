"""Writer: makes the planned change in PolicyDesk, nothing else.

Its eyes are observe() (the page as text plus numbered controls) and its hands are act(). Claude picks one tool
per turn until it calls bind; code then checks the Quote and presses Bind & Issue. The Writer never decides whether
a change is allowed (Reader) and never grades its own write (Endorse and the Judge do).
"""
import json
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError

from agent import planner, recover, verify

MAX_STEPS = 40
COMMIT_BUTTONS = ("Bind & Issue", "Resolve")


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


class Writer:
    """Sub-agent 2. One call to write() = one endorsement attempt on an already-open policy page."""

    def __init__(self, page, panel, request, llm, trace):
        self.page, self.panel, self.request, self.llm, self.trace = page, panel, request, llm, trace

    def write(self, goal, changes):
        """Returns ("bound", pending, page_said) after pressing Bind & Issue, or ("stopped", reason, rule ids)."""
        page, request = self.page, self.request
        log = []            # last few actions, so the model knows what it already did
        note = ""
        for _ in range(MAX_STEPS):
            if recover.logged_out(page):
                recover.relogin(page, self.panel, request.policy_id, self.trace)
                note = "Your session expired and PolicyDesk dropped the staged changes. Start the policy change again."
                log.clear()
            recover.dismiss_popup(page, self.trace)
            text = page.inner_text("body")
            if "ERR 0x31" in text or "ERR 0x32" in text:
                rule = "effective_over_30_days_ahead" if "ERR 0x31" in text else "backdated_without_approval"
                self.cancel_open_draft()
                return "stopped", (f"{rule}: PolicyDesk refused the effective date {request.effective_date} "
                                   f"({'0x31' if 'ERR 0x31' in text else '0x32'})"), [rule]
            seen, elements = observe(page)
            done = "\n".join(log[-8:]) or "(nothing yet)"
            content = [{"type": "text", "text": f"GOAL\n{goal}", "cache_control": {"type": "ephemeral"}},
                       {"type": "text", "text": f"DONE SO FAR\n{done}\n\n{note}\n\nPAGE\n{seen}"}]
            call = self.llm.complete(SYSTEM, [{"role": "user", "content": content}], TOOLS)
            summary = f"writer: {call.name} {json.dumps(call.args)}"
            self.trace.log("decide", summary, f"{call.text} {call.usage_note()}".strip(), model=self.llm.model,
                           tokens=call.tokens, cost=call.cost_usd)
            note = ""

            if call.name == "escalate":
                self.cancel_open_draft()
                return "stopped", call.args.get("reason", "writer escalated"), []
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
        return "stopped", f"writer gave up after {MAX_STEPS} steps", []

    def bind(self, changes):
        """Code commits: check the Quote, press Bind & Issue (and Resolve if asked), report what the page said.
        Returns a refusal string, or ("bound", pending, page_said)."""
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
        page_said = "logged_out" if recover.logged_out(page) else "bound" if "Policy Change (" in text else "error"
        self.trace.log("act", "Bind & Issue", f"page said: {page_said}")
        return "bound", pending, page_said

    def cancel_open_draft(self):
        try:
            recover.cancel_draft(self.page, self.panel, self.request.policy_id, self.trace, "stopping")
        except PlaywrightError:
            pass
