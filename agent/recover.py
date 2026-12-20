"""Getting back to a known-good state when PolicyDesk misbehaves.

Each fault has one fix, and each fix is logged as a recover event:
  popup        -> press OK on the message box before looking at the page
  timeout      -> log in again; the staged changes are gone, so the job starts over
  slow         -> long waits (SLOW_MS) instead of failing on a slow page
  stale        -> the opened policy must be the one asked for (verify.precheck)
  false_fail   -> read back: if the write landed, cancel the open draft, never Bind again
  false_success-> read back: if nothing landed, run the job again (once)
The last two are decided in after_bind() from the read-back result, not from what the page says.
"""
SLOW_MS = 30_000
MAX_RETRIES = 1


def open_session(browser, panel):
    """A new browser context (own cookies = own PolicyDesk session), logged in. Returns (context, page)."""
    context = browser.new_context()
    page = context.new_page()
    page.set_default_timeout(SLOW_MS)
    page.set_default_navigation_timeout(SLOW_MS)
    login(page, panel)
    return context, page


def login(page, panel):
    """Credentials go from Panel straight into the form. They never reach the model or the trace."""
    page.goto(f"{panel.base_url}/login")
    page.get_by_label("Username", exact=True).fill(panel.user)
    page.get_by_label("Password", exact=True).fill(panel.password)
    page.get_by_role("button", name="Log In", exact=True).click()
    page.wait_for_load_state()
    if "/login" in page.url:
        raise RuntimeError("PolicyDesk rejected the login")


def dismiss_popup(page, trace):
    """Press OK on any visible PolicyDesk Message box. Returns True if there was one."""
    dialog = page.locator('[role="dialog"]')
    for i in range(dialog.count()):
        box = dialog.nth(i)
        if box.is_visible():
            message = " ".join(box.inner_text().split())
            box.locator('input[value="OK"]').click()
            trace.log("recover", "popup: pressed OK", message)
            return True
    return False


def logged_out(page):
    return page.url.split("?")[0].endswith("/login")


def relogin(page, panel, policy_id, trace):
    """The session died (timeout). Log in again and go back to the policy page."""
    login(page, panel)
    page.goto(f"{panel.base_url}/policy/{policy_id}")
    page.wait_for_load_state()
    trace.log("recover", "timeout: logged in again", "staged changes were lost; job restarts")


def after_bind(result, page_said):
    """What to do after Bind & Issue, from the read-back (WriteResult) and what the page claimed.

    Returns one of:
      "done"         the write landed and matches
      "cancel_draft" the write landed but the page showed an error (false_fail): close the draft, don't Bind again
      "retry"        nothing landed (false_success, or a dead session): safe to run the job again
      "escalate"     something landed but it's wrong: a human has to look, retrying could make it worse
    """
    if result.status == "verified":
        return "cancel_draft" if page_said == "error" else "done"
    if result.status == "unconfirmed":
        return "retry"
    return "escalate"


def cancel_draft(page, panel, policy_id, trace, why):
    page.goto(f"{panel.base_url}/policy/{policy_id}")
    page.wait_for_load_state()
    dismiss_popup(page, trace)
    button = page.get_by_role("button", name="Cancel Policy Change", exact=True)
    if button.count():
        button.first.click()
        page.wait_for_load_state()
        trace.log("recover", "closed the open draft", why)
