"""v0, the naive loop Endorse is measured against (--agent baseline). Keep it frozen.

Same model, same page reader (observe) and same actions (act), but none of the safety:
no SOP decision or code gates, no precheck, it presses Bind & Issue itself, it trusts whatever the page says,
no read-back, no recovery, no asking a human. It stops when the model says it's done.
"""
import json

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from contracts.agent import Outcome

from agent import recover
from agent.trace import Trace
from agent.writer import MAX_STEPS, TOOLS, act, observe, tool
from agent.models import Claude

BASE_TOOLS = [t for t in TOOLS if t["name"] not in ("bind", "escalate")] + [
    tool("done", "The change request is finished.", {"summary": {"type": "string"}}, ["summary"]),
    tool("escalate", "The request can't be done.", {"reason": {"type": "string"}}, ["reason"]),
]

SYSTEM = """You operate PolicyDesk 2004, an insurance admin panel. Make the policy change described in the request.
Each turn you get the page as text and its controls with refs. Call exactly one tool per turn.
Call done when the change is bound."""


def run_case(request, panel, model, trace_path, ask_human, llm=None):
    llm = llm or Claude(model)
    trace = Trace(request.case_id, trace_path)
    task = request.model_dump_json(exclude={"confidence"}, indent=1)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                _, page = recover.open_session(browser, panel)
                trace.log("act", "log in", "PolicyDesk session open")
                log = []
                for _ in range(MAX_STEPS):
                    seen, elements = observe(page)
                    content = f"REQUEST\n{task}\n\nDONE SO FAR\n{chr(10).join(log[-8:]) or '(nothing yet)'}\n\nPAGE\n{seen}"
                    call = llm.complete(SYSTEM, [{"role": "user", "content": content}], BASE_TOOLS)
                    summary = f"{call.name} {json.dumps(call.args)}"
                    trace.log("decide", summary, call.text, model=llm.model, tokens=call.tokens, cost=call.cost_usd)
                    if call.name == "done":
                        trace.log("done", "model says done", call.args.get("summary", ""))
                        return Outcome(status="done", reason=call.args.get("summary", ""))
                    if call.name == "escalate":
                        trace.log("escalate", call.args.get("reason", ""))
                        return Outcome(status="escalated", reason=call.args.get("reason", ""))
                    if call.name == "click" and elements and any(
                            e["ref"] == call.args.get("ref") and e["name"] in ("Bind & Issue", "Resolve") for e in elements):
                        page.locator(f'[data-ref="{call.args["ref"]}"]').click()
                        page.wait_for_load_state()
                        result = "clicked"
                    else:
                        try:
                            result = act(page, call, elements, "", request.documents)
                        except (PlaywrightError, ValueError, KeyError) as exc:
                            result = f"failed: {str(exc).splitlines()[0][:200]}"
                    trace.log("act", summary, result, ok=not result.startswith("failed"))
                    log.append(f"{summary} -> {result}")
                return Outcome(status="error", reason=f"no done after {MAX_STEPS} steps")
            finally:
                browser.close()
    except Exception as exc:
        trace.log("done", "crashed", f"{type(exc).__name__}: {exc}", ok=False)
        return Outcome(status="error", reason=f"{type(exc).__name__}: {str(exc).splitlines()[0][:200]}")
    finally:
        trace.close()
