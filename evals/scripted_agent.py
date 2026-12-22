import re
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

from contracts.agent import Outcome
from contracts.change_request import AddressChange, ChangeRequest
from contracts.trace import TraceEvent

REQUESTS = {
    "C-0001": ChangeRequest(
        case_id="C-0001",
        policy_id="LSM-2048813",
        requester_email="dana.whitcombe@mailbox.example",
        effective_date="2026-12-20",
        changes=[AddressChange(type="address", street="1290 Larkspur Ln", city="Georgetown", state="TX", zip="78628")],
    ),
}


def run_case(request, panel, model, trace_path, ask_human):
    scripted = REQUESTS.get(request.case_id)
    if scripted is None:
        return Outcome(status="error", reason="no scripted request")
    endorsement_id = run(scripted, panel.base_url, panel.user, panel.password, trace_path)
    return Outcome(status="done", reason=f"bound {endorsement_id}")


def run(request, base_url, user, password, trace_path):
    trace_path = Path(trace_path)
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    change = next(c for c in request.changes if c.type == "address")
    step = 0

    with trace_path.open("w") as trace, sync_playwright() as p:

        def log(kind, summary, output="", ok=True):
            nonlocal step
            step += 1
            event = TraceEvent(
                case_id=request.case_id,
                step=step,
                ts=datetime.now(timezone.utc).isoformat(),
                kind=kind,
                input_summary=summary,
                output=output,
                ok=ok,
            )
            trace.write(event.model_dump_json() + "\n")

        def button(name):
            return page.get_by_role("button", name=name, exact=True)

        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(10_000)
        try:
            page.goto(f"{base_url}/login")
            page.get_by_label("Username", exact=True).fill(user)
            page.get_by_label("Password", exact=True).fill(password)
            button("Log In").click()
            page.get_by_label("Search", exact=True).wait_for()
            log("act", "log in", user)

            page.get_by_label("Search", exact=True).fill(request.policy_id)
            button("Search").click()
            log("act", "search policy", request.policy_id)

            page.get_by_role("link", name=request.policy_id, exact=True).click()
            log("act", "open policy", request.policy_id)

            button("Start Policy Change").click()
            page.get_by_label("Effective Date", exact=True).fill(request.effective_date)
            button("Continue").click()
            button("Cancel Policy Change").wait_for()
            log("act", "start policy change", request.effective_date)

            page.get_by_role("link", name="Address", exact=True).click()
            log("act", "open Address tab")

            garaging = page.locator("form").filter(has=button("Update Address"))
            for label, value in (("Street", change.street), ("City", change.city), ("State", change.state),
                                 ("ZIP", change.zip)):
                garaging.get_by_label(label, exact=True).fill(value)
                log("act", f"fill {label}", value)

            button("Update Address").click()
            log("act", "click Update Address")

            button("Quote").click()
            delta = page.locator("tr", has_text="Premium Change (prorated)").inner_text()
            log("act", "click Quote", " ".join(delta.split()))

            button("Bind & Issue").click()
            page.get_by_role("heading", name="Policy Change (Bound)", exact=True).wait_for()
            endorsement_id = re.search(r"END-\d+", page.inner_text("body")).group(0)
            log("act", f"click Bind & Issue: {endorsement_id}", "Bind & Issue (save)")

            log("done", "address change bound", endorsement_id)
            return endorsement_id
        except Exception as exc:
            log("done", "scripted run failed", f"{type(exc).__name__}: {exc}", ok=False)
            raise
        finally:
            browser.close()
