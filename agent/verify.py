"""Knowing what the policy really says, before and after a write.

read_policy   reads Summary, Drivers, Vehicles and History into a snapshot dict
precheck      the open page is the policy we were asked to change (guards against stale search)
predict       snapshot + changes -> the snapshot we expect after binding
write_intents one C8 WriteIntent per change, carrying the part of the prediction it owns
read_back     a fresh login (new session, nothing cached) reads the policy again
diff          prediction vs read-back -> C8 WriteResult (verified / mismatch / unconfirmed)
check_quote   the Quote screen lists exactly what we meant to change, before Bind is pressed
"""
import copy
import re

from contracts.write_intent import WriteIntent, WriteResult

from agent import recover

ADDRESS_KEYS = ("street", "city", "state", "zip")
POLICY_KEYS = [f"{kind}_{key}" for kind in ("garaging", "mailing") for key in ADDRESS_KEYS]
DRIVER_TYPES = ("add_driver", "remove_driver", "name_correction")

TABLES_JS = """() => [...document.querySelectorAll('table')]
  .filter(t => !t.closest('[role=dialog]'))
  .map(t => [...t.rows].map(r => [...r.cells].map(c => c.innerText.trim())))"""


def full_name(first, last, suffix=""):
    return " ".join(part for part in (first, last, suffix) if part)


def norm(value):
    return " ".join(str(value).split()).casefold()


def tables(page):
    return page.evaluate(TABLES_JS)


def table_with(page, header):
    """Rows (header dropped) of the first table whose header row starts with `header`."""
    for rows in tables(page):
        if rows and rows[0][: len(header)] == header:
            return [r for r in rows[1:] if len(r) >= len(header)]
    return []


def split_address(text):
    match = re.fullmatch(r"(.*)\n(.*), ([A-Z]{2}) (\d{5})", text.strip())
    return dict(zip(ADDRESS_KEYS, match.groups())) if match else dict.fromkeys(ADDRESS_KEYS, "")


def open_tab(page, base_url, policy_id, tab, trace):
    page.goto(f"{base_url}/policy/{policy_id}?tab={tab}")
    page.wait_for_load_state()
    recover.dismiss_popup(page, trace)


def read_policy(page, base_url, policy_id, trace):
    open_tab(page, base_url, policy_id, "summary", trace)
    summary = {}
    for rows in tables(page):
        summary.update({r[0]: r[1] for r in rows if len(r) == 2})
    policy = {"id": policy_id, "insured_name": summary.get("Insured", ""), "insured_email": summary.get("Email", "")}
    for kind, label in (("garaging", "Garaging Address"), ("mailing", "Mailing Address")):
        policy.update({f"{kind}_{k}": v for k, v in split_address(summary.get(label, "")).items()})

    open_tab(page, base_url, policy_id, "drivers", trace)
    drivers = [dict(zip(("name", "dob", "license_no", "license_state", "relation"), r[:5]))
               for r in table_with(page, ["Name", "DOB", "License", "State", "Relation"])]
    open_tab(page, base_url, policy_id, "vehicles", trace)
    vehicles = [dict(zip(("vin", "year", "make", "model"), r[:4]))
                for r in table_with(page, ["VIN", "Year", "Make", "Model"])]
    open_tab(page, base_url, policy_id, "history", trace)
    endorsements = [dict(zip(("id", "type", "effective_date", "status"), r[:4]))
                    for r in table_with(page, ["Endorsement", "Type", "Effective", "Status"])]
    return {"policy": policy, "drivers": drivers, "vehicles": vehicles, "endorsements": endorsements}


def read_back(browser, panel, policy_id, trace):
    """Read the policy in a brand new session. Returns None if the read itself fails."""
    context = None
    try:
        context, page = recover.open_session(browser, panel)
        return read_policy(page, panel.base_url, policy_id, trace)
    except Exception as exc:
        trace.log("verify", "read-back failed", f"{type(exc).__name__}: {exc}", ok=False)
        return None
    finally:
        if context:
            context.close()


def precheck(page, policy_id):
    """'' if the open page is policy_id's page, else what's wrong."""
    heading = page.locator("h3").first
    text = heading.inner_text() if heading.count() else ""
    if not text.startswith(f"Policy {policy_id} "):
        return f"expected policy {policy_id}, page shows {text!r}"
    return ""


def find_driver(drivers, first, last):
    want = norm(full_name(first, last))
    return [d for d in drivers if norm(d["name"]) == want or norm(d["name"]).startswith(want + " ")]


def find_vehicle(vehicles, change):
    """By VIN, else by year, make and model. With no year (intake couldn't read it) make and model alone; callers
    still need exactly one match."""
    if change.old_vin:
        return [v for v in vehicles if norm(v["vin"]) == norm(change.old_vin)]
    keys = ("make", "model") if change.old_year is None else ("year", "make", "model")
    return [v for v in vehicles if all(norm(v[k]) == norm(getattr(change, f"old_{k}")) for k in keys)]


def apply(state, c):
    policy = state["policy"]
    if c.type in ("address", "mailing_address"):
        kind = "garaging" if c.type == "address" else "mailing"
        policy.update({f"{kind}_{k}": getattr(c, k) for k in ADDRESS_KEYS})
    elif c.type == "add_driver":
        state["drivers"].append({"name": full_name(c.first, c.last, c.suffix), "dob": c.dob, "license_no": c.license_no,
                                 "license_state": c.license_state.upper(), "relation": c.relation})
    elif c.type == "remove_driver":
        gone = find_driver(state["drivers"], c.first, c.last)
        state["drivers"] = [d for d in state["drivers"] if d not in gone]
    elif c.type == "name_correction":
        for d in find_driver(state["drivers"], c.driver_first, c.driver_last):
            d["name"] = full_name(c.new_first, c.new_last, c.new_suffix)
    elif c.type == "replace_vehicle":
        gone = find_vehicle(state["vehicles"], c)
        state["vehicles"] = [v for v in state["vehicles"] if v not in gone]
        state["vehicles"].append({"vin": c.new_vin.upper(), "year": str(c.year), "make": c.make, "model": c.model})


def predict(before, changes):
    state = copy.deepcopy(before)
    for c in changes:
        apply(state, c)
    return state


def write_intents(case_id, job, policy_id, changes, predicted):
    intents = []
    for c in changes:
        if c.type in ("address", "mailing_address"):
            kind = "garaging" if c.type == "address" else "mailing"
            expected = {f"{kind}_{k}": predicted["policy"][f"{kind}_{k}"] for k in ADDRESS_KEYS}
        elif c.type in DRIVER_TYPES:
            expected = {"drivers": predicted["drivers"]}
        else:
            expected = {"vehicles": predicted["vehicles"]}
        intents.append(WriteIntent(case_id=case_id, step=job, policy_id=policy_id, change=c, expected=expected))
    return intents


def rows(items, keys):
    return sorted(tuple(norm(item.get(k, "")) for k in keys) for item in items)


def diff(before, after, intents, effective_date, pending):
    """Everything the intents expect, and everything else exactly as before. Exactly one new endorsement.

    Pending UW means nothing is applied yet, so the policy itself must be unchanged."""
    if after is None:
        return WriteResult(status="unconfirmed", diff={"read_back": {"want": "a readable policy", "got": None}})
    want = {}
    if not pending:
        for intent in intents:
            want.update(intent.expected)
    problems = {}
    for key in POLICY_KEYS:
        target = want.get(key, before["policy"][key])
        if norm(target) != norm(after["policy"][key]):
            problems[key] = {"want": target, "got": after["policy"][key]}
    for table, keys in (("drivers", ("name", "dob", "license_no", "license_state", "relation")),
                        ("vehicles", ("vin", "year", "make", "model"))):
        target = want.get(table, before[table])
        if rows(target, keys) != rows(after[table], keys):
            problems[table] = {"want": target, "got": after[table]}

    old = {e["id"] for e in before["endorsements"]}
    new = [e for e in after["endorsements"] if e["id"] not in old]
    status = "PENDING UW" if pending else "BOUND"
    if len(new) != 1 or new[0]["effective_date"] != effective_date or new[0]["status"] != status:
        problems["endorsements"] = {"want": f"1 new, {status}, effective {effective_date}", "got": new}

    if not problems:
        return WriteResult(status="verified")
    return WriteResult(status="unconfirmed" if unchanged(before, after) else "mismatch", diff=problems)


def unchanged(before, after):
    """Nothing at all was written: same policy fields, same drivers and vehicles, no new endorsement."""
    return (all(norm(before["policy"][k]) == norm(after["policy"][k]) for k in POLICY_KEYS)
            and rows(before["drivers"], ("name", "dob", "license_no")) == rows(after["drivers"], ("name", "dob", "license_no"))
            and rows(before["vehicles"], ("vin",)) == rows(after["vehicles"], ("vin",))
            and [e["id"] for e in before["endorsements"]] == [e["id"] for e in after["endorsements"]])


def quote_key(c):
    """The text that must appear on the Quote screen for this change."""
    if c.type in ("address", "mailing_address"):
        return c.street
    if c.type in ("add_driver", "remove_driver"):
        return full_name(c.first, c.last)
    if c.type == "name_correction":
        return full_name(c.new_first, c.new_last)
    return c.new_vin


def check_quote(page, policy_id, changes, effective_date):
    """Problems with the Quote screen ([] = fine). Also returns whether it shows a UW referral."""
    text = page.inner_text("body")
    if f"Policy Change Quote" not in text or policy_id not in text:
        return ["this is not the Policy Change Quote page"], False
    quote = table_with(page, ["Change", "Current", "New"])
    staged = [r for r in quote if r[0] not in ("Effective Date", "Approval Code", "Description", "Premium (6 mo)",
                                                "Term", "Premium Change (prorated)")]
    lines = {"address": 4, "mailing_address": 4}
    want = sum(lines.get(c.type, 1) for c in changes)
    problems = []
    if len(staged) != want:
        problems.append(f"quote lists {len(staged)} change lines, expected {want}")
    flat = norm(" ".join(" ".join(r) for r in quote))
    for c in changes:
        key = quote_key(c)
        if norm(key) not in flat:
            problems.append(f"quote doesn't show {c.type} {key!r}")
    effective = next((r[2] for r in quote if r[0] == "Effective Date"), "")
    if effective != effective_date:
        problems.append(f"quote effective date is {effective!r}, expected {effective_date!r}")
    if "MISSING" in text:
        problems.append("a required document is MISSING (upload the bill of sale)")
    return problems, "UW REFERRAL" in text
