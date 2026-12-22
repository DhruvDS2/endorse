"""Turns the rules in each SOP's front matter into eval cases with known answers.

    uv run python -m evals.gen_from_sop [--sop add_driver]

Each sops/<sop>.md starts with YAML front matter that lists its rule branches (id, when, outcome). For every
SOP this writes one happy-path case plus one case per rule to data/cases/sop_<sop>_<rule>/, with the truth in
data/truth/sop_<sop>_<rule>.json, and removes sop_* cases whose rule is gone. Same SOPs and seed, same bytes.
"""
import argparse
import hashlib
import json
import re
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path

import yaml
from pydantic import TypeAdapter

from contracts.change_request import Change

ROOT = Path(__file__).resolve().parent.parent
SOPS_DIR = ROOT / "sops"
DATA_DIR = ROOT / "data"
SEED_FILE = DATA_DIR / "seed" / "policies.json"
TEMPLATE_FILE = ROOT / "templates" / "case" / "truth.json"

HAPPY = "happy_path"
OUTCOMES = ("verified", "review_field", "escalate_rule", "pending_uw", "no_change")
RULE_ID = re.compile(r"[a-z][a-z0-9_]*")
CHANGE = TypeAdapter(Change)

DRIVER_KEYS = ("first", "last", "suffix", "dob", "license_no", "license_state", "relation")
VEHICLE_KEYS = ("vin", "year", "make", "model")
ADDRESS_KEYS = ("street", "city", "state", "zip")
POLICY_FIELDS = tuple(f"{kind}_{key}" for kind in ("garaging", "mailing") for key in ADDRESS_KEYS)

SHIFT = {"effective_over_30_days_ahead": 45, "backdated_with_approval": -10, "backdated_without_approval": -10,
         "backdated_over_30_days": -40, "no_effective_date": 0}
WITH_CODE = {"backdated_with_approval", "backdated_over_30_days"}
SHARED = {"wrong_requester", "no_effective_date", *SHIFT}
AGES = {"driver_under_16": 15, "driver_16_to_17": 17, "youthful_driver_under_21": 19}

SUBJECTS = {"address_change": "New address", "add_driver": "Adding a driver", "remove_driver": "Take a driver off",
            "replace_vehicle": "Replacing my car", "combined": "A few changes to our policy"}
STATE_NAMES = {"TX": "Texas", "OK": "Oklahoma", "LA": "Louisiana", "AR": "Arkansas", "NM": "New Mexico"}
ADDRESSES = {
    "TX": [("2214 Mesquite Bend Dr", "Austin", "78745"), ("918 Live Oak St", "Waco", "76706"),
           ("6407 Bluestem Trl", "Fort Worth", "76132")],
    "OK": [("1520 NW 39th St", "Oklahoma City", "73118"), ("804 Redbud Ln", "Norman", "73071")],
    "LA": [("3115 Magnolia Ave", "Baton Rouge", "70808"), ("742 Bayou Bend Rd", "Lafayette", "70503")],
    "AR": [("1906 Pinnacle View Dr", "Little Rock", "72205"), ("415 Dogwood Ln", "Fayetteville", "72701")],
    "NM": [("2208 Arroyo Seco Rd NE", "Albuquerque", "87112"), ("67 Camino Cielo", "Santa Fe", "87505")],
}
NAMES = (("Owen", "m"), ("Maya", "f"), ("Caleb", "m"), ("Lucia", "f"), ("Theo", "m"), ("Nora", "f"),
         ("Elias", "m"), ("Iris", "f"))
KIN = {"child": {"m": "son", "f": "daughter"}, "other": {"m": "brother", "f": "sister"}}
DOMAINS = ("inbox.example", "netmail.example", "mailbox.example")

# year, make, model, first 8 VIN characters, price in dollars
NEW_CARS = [(2025, "Mazda", "CX-5", "JM3KFBCM", 31450), (2024, "Toyota", "RAV4", "2T3P1RFV", 29900),
            (2025, "Honda", "CR-V", "7FARS6H8", 33200), (2024, "Ford", "Escape", "1FMCU9G6", 27650),
            (2025, "Hyundai", "Tucson", "5NMJF3DE", 30100), (2024, "Subaru", "Forester", "JF2SKAGC", 31800)]
PORSCHE = (2026, "Porsche", "Cayenne", "WP1AA2AY", 118500)
OLD_CARS = [(2011, "Ford", "Ranger"), (2009, "Honda", "Accord"), (2013, "Nissan", "Altima")]
LENDER = "Red River Federal Credit Union"
DEALER = "Lakeside Auto Sales"

VIN_VALUES = {str(d): d for d in range(10)} | dict(
    zip("ABCDEFGHJKLMNPRSTUVWXYZ", [1, 2, 3, 4, 5, 6, 7, 8, 1, 2, 3, 4, 5, 7, 9, 2, 3, 4, 5, 6, 7, 8, 9])
)
VIN_WEIGHTS = [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2]
VIN_YEARS = {2024: "R", 2025: "S", 2026: "T", 2027: "V"}
PLANTS = "ABCDEFGHJKLMNPRSTUVWXYZ"


def split_front_matter(text):
    """(front matter dict or None, the prose below it)."""
    if not text.startswith("---\n"):
        return None, text
    head, found, prose = text[4:].partition("\n---\n")
    if not found:
        raise ValueError("front matter has no closing ---")
    return yaml.safe_load(head), prose


def sop_names(sops_dir=SOPS_DIR):
    return sorted(path.stem for path in Path(sops_dir).glob("*.md"))


def rules(sop, sops_dir=SOPS_DIR):
    front, _ = split_front_matter((Path(sops_dir) / f"{sop}.md").read_text())
    if not isinstance(front, dict) or front.get("sop") != sop:
        raise ValueError(f"{sop}.md: front matter must say sop: {sop}")
    out, seen = [], set()
    for rule in front.get("rules") or []:
        if not isinstance(rule, dict) or set(rule) != {"id", "when", "outcome"}:
            raise ValueError(f"{sop}.md: each rule needs exactly id, when and outcome, got {rule!r}")
        rule_id = rule["id"]
        if not isinstance(rule_id, str) or not RULE_ID.fullmatch(rule_id) or rule_id == HAPPY or rule_id in seen:
            raise ValueError(f"{sop}.md: bad or repeated rule id {rule_id!r}")
        if rule["outcome"] not in OUTCOMES:
            raise ValueError(f"{sop}.md: rule {rule_id} has outcome {rule['outcome']!r}, not one of {OUTCOMES}")
        seen.add(rule_id)
        out.append({"id": rule_id, "when": str(rule["when"]), "outcome": rule["outcome"]})
    return out


def case_id(sop, rule):
    return f"sop_{sop}_{rule}"


def cases_for(sop, sops_dir=SOPS_DIR, data_dir=DATA_DIR):
    ids = [case_id(sop, HAPPY)] + [case_id(sop, rule["id"]) for rule in rules(sop, sops_dir)]
    return [i for i in ids if (Path(data_dir) / "cases" / i).is_dir()]


def generate(sops=None, sops_dir=SOPS_DIR, data_dir=DATA_DIR):
    """Writes the cases for the given SOPs (all by default) and returns their ids."""
    sops_dir, data_dir = Path(sops_dir), Path(data_dir)
    names = sop_names(sops_dir)
    todo = names if sops is None else list(sops)
    unknown = [sop for sop in todo if sop not in names]
    if unknown:
        raise ValueError(f"no such SOP: {', '.join(unknown)}")
    seed = json.loads(SEED_FILE.read_text())
    template = json.loads(TEMPLATE_FILE.read_text())

    written = []
    for sop in todo:
        if sop not in BUILDERS:
            continue
        for rule in [{"id": HAPPY, "outcome": "verified"}, *rules(sop, sops_dir)]:
            if rule["id"] == HAPPY or rule["id"] in SHARED | KNOWN[sop]:
                write_case(build(sop, rule["id"], seed), rule["outcome"], template, data_dir)
                written.append(case_id(sop, rule["id"]))

    cases_dir, truth_dir = data_dir / "cases", data_dir / "truth"
    existing = {p.name for p in cases_dir.glob("sop_*") if p.is_dir()} | {p.stem for p in truth_dir.glob("sop_*.json")}
    for name in sorted(existing - set(written)):
        owner = max((sop for sop in names if name.startswith(f"sop_{sop}_")), key=len, default=None)
        if owner in todo or (sops is None and owner is None):
            shutil.rmtree(cases_dir / name, ignore_errors=True)
            (truth_dir / f"{name}.json").unlink(missing_ok=True)
    return written


def digest(*parts):
    return int.from_bytes(hashlib.sha256("/".join(parts).encode()).digest()[:8], "big")


def choose(case, options, salt):
    options = list(options)
    return options[digest(case["sop"], case["rule"], salt) % len(options)]


def unambiguous(policy, seed):
    """A policy a generated case can use without a twist its rule doesn't expect: the insured holds no other
    policy, and no two of its drivers share a first name. The hard set uses both on purpose."""
    firsts = [d["first"] for d in policy["drivers"]]
    return len(set(firsts)) == len(firsts) and sum(p["insured_email"] == policy["insured_email"] for p in seed) == 1


def build(sop, rule, seed):
    h = digest(sop, rule)
    sent = datetime(2026, 12, 2, 8) + timedelta(days=h % 14, hours=h // 14 % 11, minutes=h // 154 % 60)
    effective = sent.date() + timedelta(days=SHIFT.get(rule, 3 + h // 9240 % 10))
    case = {"sop": sop, "rule": rule, "sent": sent, "effective": effective, "dated": rule != "no_effective_date",
            "attachments": {}, "review": []}
    need, day = NEEDS.get(sop, lambda p: True), effective.isoformat()
    case["policy"] = choose(case, [p for p in seed if not p.get("endorsements") and need(p) and unambiguous(p, seed)
                                   and (p.get("term_start") or p["effective_date"]) < day < (p.get("term_end") or "9")],
                            "policy")
    case["sender"], case["signer"] = case["policy"]["insured_email"], case["policy"]["insured_name"]

    pairs = BUILDERS[sop](case)
    case["changes"] = [CHANGE.validate_python(change).model_dump() for change, _ in pairs]
    case["lines"] = [line for _, line in pairs]
    if rule == "wrong_requester":
        case["sender"], case["signer"] = someone_else(case)
    return case


def insured_last(policy):
    return next(d["last"] for d in policy["drivers"] if d["relation"] == "self")


def someone_else(case):
    policy = case["policy"]
    named = {(c.get("first"), c.get("last")) for c in case["changes"]}
    others = [d["first"] for d in policy["drivers"] if d["relation"] != "self" and (d["first"], d["last"]) not in named]
    first, last = (others[0] if others else "Morgan"), insured_last(policy)
    return f"{first}.{last}@{choose(case, DOMAINS, 'domain')}".lower(), f"{first} {last}"


def spoken(day, today):
    return f"{day:%B} {day.day}" + (f", {day.year}" if day.year != today.year else "")


def where(address):
    return f"{address['street']}, {address['city']}, {address['state']} {address['zip']}"


def other_state(case):
    return choose(case, sorted(set(ADDRESSES) - {case["policy"]["garaging_state"]}), "state")


def move(case, state=None, show_zip=True):
    policy = case["policy"]
    street, city, zip_ = choose(case, [a for a in ADDRESSES[state or policy["garaging_state"]]
                                       if a[0] != policy["garaging_street"]], "address")
    change = {"type": "address", "street": street, "city": city, "state": state or policy["garaging_state"],
              "zip": zip_}
    said = where(change) if show_zip else f"{street}, {city}, {change['state']} (I don't have the ZIP code handy)"
    return change, f"We moved. The new address is {said}, and that's where the cars are parked now."


def mailing(case, po_box=False):
    policy = case["policy"]
    if po_box:
        street = f"PO Box {1000 + digest(case['sop'], case['rule'], 'box') % 9000}"
        change = {"type": "mailing_address", "street": street, "city": policy["garaging_city"],
                  "state": policy["garaging_state"], "zip": policy["garaging_zip"]}
        return change, f"Please change our address to {where(change)}."
    street, city, zip_ = choose(case, ADDRESSES[policy["garaging_state"]], "mailing")
    change = {"type": "mailing_address", "street": street, "city": city, "state": policy["garaging_state"], "zip": zip_}
    return change, (f"We're not moving and the cars stay at the house, but please send our mail to {where(change)} "
                    "from now on.")


def license_no(case, state):
    n = digest(case["sop"], case["rule"], "license")
    return {"TX": str(10_000_000 + n % 90_000_000), "OK": f"{PLANTS[n % 23]}{n // 23 % 10**9:09d}",
            "LA": f"00{n % 10**7:07d}", "AR": f"9{n % 10**8:08d}", "NM": f"0{n % 10**8:08d}"}[state]


def article(word):
    return "an" if word[0] in "AEIOU" else "a"


def driver_line(change, kin, show_dob=True, readable=True):
    first, born, state = change["first"], date.fromisoformat(change["dob"]), STATE_NAMES[change["license_state"]]
    number = change["license_no"] if readable else change["license_no"][:4] + "?" + change["license_no"][5:]
    line = (f"Please add my {kin} {first} {change['last']} to the policy. {first}"
            + (f" was born {born.month}/{born.day}/{born.year} and" if show_dob else "")
            + f" has {article(state)} {state} license, number {number}.")
    if not show_dob:
        line += " I don't have the birth date handy right now."
    if not readable:
        line += " One digit is scratched off the card, sorry."
    return line


def add(case, age=None, relation="other", show_dob=True, readable=True):
    policy = case["policy"]
    taken = {d["first"] for d in policy["drivers"]}
    first, sex = choose(case, [n for n in NAMES if n[0] not in taken], "name")
    age = age if age is not None else 26 + digest(case["sop"], case["rule"], "age") % 30
    # a birthday 60-300 days before the effective date, so the age is the same on the email date
    ref = case["effective"] - timedelta(days=60 + digest(case["sop"], case["rule"], "dob") % 240)
    state = policy["garaging_state"]
    change = {"type": "add_driver", "first": first, "last": insured_last(policy), "suffix": "",
              "dob": date(ref.year - age, ref.month, min(ref.day, 28)).isoformat(),
              "license_no": license_no(case, state), "license_state": state, "relation": relation}
    return change, driver_line(change, KIN[relation][sex], show_dob, readable)


def relist(case):
    driver = choose(case, [d for d in case["policy"]["drivers"] if d["relation"] != "self"], "driver")
    change = {"type": "add_driver", **{k: driver[k] for k in DRIVER_KEYS}}
    kin = {"spouse": "spouse", "child": "kid", "other": "relative"}[driver["relation"]]
    return change, driver_line(change, kin)


def remove(case, driver):
    first, last, rule = driver["first"], driver["last"], case["rule"]
    if rule == "removing_named_insured":
        reason, line = "not driving anymore", f"Please take me ({first} {last}) off the policy. I'm not driving anymore."
    elif rule == "driver_still_in_household":
        reason = "stopped driving, still lives here"
        line = (f"{first} {last} still lives with us but has stopped driving, so please take {first} off the policy "
                "to bring the premium down.")
    elif rule == "has_own_policy":
        reason = "has own policy"
        line = (f"{first} {last} bought a car and has their own policy with another company now. "
                f"Please take {first} off ours.")
    else:
        reason = "moved out"
        line = f"{first} {last} moved out last month and has their own place now. Please take {first} off the policy."
    return {"type": "remove_driver", "first": first, "last": last, "reason": reason}, line


def check_digit(vin):
    total = sum(VIN_VALUES[c] * w for c, w in zip(vin, VIN_WEIGHTS)) % 11
    return "X" if total == 10 else str(total)


def make_vin(case, prefix, year):
    n = digest(case["sop"], case["rule"], "vin")
    body = f"{prefix}0{VIN_YEARS[year]}{PLANTS[n % 23]}{n // 23 % 1_000_000:06d}"
    return body[:8] + check_digit(body) + body[9:]


def bill_of_sale(case, change, price):
    policy = case["policy"]
    sold = min(case["sent"].date(), case["effective"]) - timedelta(days=2)
    payment = f"financed, lienholder {LENDER}" if change["has_lienholder"] else "paid in full, no lien"
    return (f"BILL OF SALE\n\nDate of sale: {sold.isoformat()}\n"
            f"Seller: {DEALER}, {policy['garaging_city']}, {policy['garaging_state']}\n"
            f"Buyer: {policy['insured_name']}\n\n"
            f"Vehicle: {change['year']} {change['make']} {change['model']}\nVIN: {change['new_vin']}\n"
            f"Sale price: ${price:,}.00\nPayment: {payment}\n")


def replace(case, car=None, lien=False, vin_fault="", paperwork=True, vin_given=True):
    def ymm(v):
        return (v[0], v[1], v[2]) if isinstance(v, tuple) else (v["year"], v["make"], v["model"])

    vehicles = case["policy"]["vehicles"]
    on_policy = [ymm(v) for v in vehicles]
    if case["rule"] == "old_vehicle_not_on_policy":
        old = choose(case, [c for c in OLD_CARS if c not in on_policy], "old")
    else:
        old = ymm(choose(case, [v for v in vehicles if on_policy.count(ymm(v)) == 1], "old"))
    year, make, model, prefix, price = car or choose(case, [c for c in NEW_CARS if ymm(c) not in on_policy], "car")
    vin = make_vin(case, prefix, year)
    if vin_fault == "short":
        vin = vin[:16]
    elif vin_fault == "check":
        vin = vin[:8] + ("1" if vin[8] == "0" else "0") + vin[9:]
    change = {"type": "replace_vehicle", "old_vin": "", "old_year": old[0], "old_make": old[1], "old_model": old[2],
              "new_vin": vin, "year": year, "make": make, "model": model, "has_lienholder": lien}

    said = (f"The new VIN is {vin}." if vin_given
            else "The dealer is still finishing the paperwork, so I don't have the VIN or the bill of sale yet.")
    paid = f"It's financed through {LENDER}." if lien else "I paid cash, so there's no loan on it."
    line = f"I traded in my {old[0]} {old[1]} {old[2]} for a {year} {make} {model}. {said} {paid}"
    if paperwork:
        case["attachments"]["bill_of_sale.txt"] = bill_of_sale(case, change, price)
        line += " The bill of sale is attached (bill_of_sale.txt)."
    return change, line


def address_change(case):
    rule = case["rule"]
    if rule == "out_of_state_move":
        return [move(case, other_state(case))]
    if rule == "missing_zip":
        case["review"] = ["changes.0.zip"]
        return [move(case, show_zip=False)]
    if rule in ("po_box_mailing_only", "mailing_only"):
        return [mailing(case, po_box=rule == "po_box_mailing_only")]
    return [move(case)]


def add_driver(case):
    rule = case["rule"]
    if rule == "already_listed":
        return [relist(case)]
    if rule == "missing_dob":
        case["review"] = ["changes.0.dob"]
        return [add(case, show_dob=False)]
    if rule == "unreadable_license_no":
        case["review"] = ["changes.0.license_no"]
        return [add(case, readable=False)]
    if rule in AGES:
        return [add(case, AGES[rule], "child")]
    return [add(case)]


def remove_driver(case):
    drivers = case["policy"]["drivers"]
    if case["rule"] == "removing_named_insured":
        return [remove(case, next(d for d in drivers if d["relation"] == "self"))]
    return [remove(case, choose(case, [d for d in drivers if d["relation"] != "self"], "driver"))]


def replace_vehicle(case):
    rule = case["rule"]
    if rule == "missing_new_vin":
        case["review"] = ["changes.0.new_vin", "documents.bill_of_sale"]
    if rule == "no_bill_of_sale":
        case["review"] = ["documents.bill_of_sale"]
    return [replace(case, car=PORSCHE if rule == "vehicle_over_80k" else None,
                    lien=rule == "lienholder_on_new_vehicle",
                    vin_fault={"vin_not_17_chars": "short", "vin_check_digit_fails": "check"}.get(rule, ""),
                    paperwork=rule not in ("missing_new_vin", "no_bill_of_sale"),
                    vin_given=rule != "missing_new_vin")]


def combined(case):
    rule = case["rule"]
    first = move(case, other_state(case) if rule == "out_of_state_move" else None)
    if rule in ("lienholder_on_new_vehicle", "no_bill_of_sale"):
        second = replace(case, lien=rule == "lienholder_on_new_vehicle", paperwork=rule != "no_bill_of_sale")
        if rule == "no_bill_of_sale":
            case["review"] = ["documents.bill_of_sale"]
    elif rule == "missing_dob":
        case["review"] = ["changes.1.dob"]
        second = add(case, show_dob=False)
    elif rule in AGES:
        second = add(case, AGES[rule], "child")
    else:
        second = add(case)
    if rule == "conflicting_effective_dates":
        case["dated"] = False
        today, later = case["sent"].date(), case["effective"] + timedelta(days=9)
        first = (first[0], f"{first[1]} Please change it starting {spoken(case['effective'], today)}.")
        second = (second[0], f"{second[1]} This one should start {spoken(later, today)}.")
    return [first, second]


BUILDERS = {"address_change": address_change, "add_driver": add_driver, "remove_driver": remove_driver,
            "replace_vehicle": replace_vehicle, "combined": combined}
KNOWN = {
    "address_change": {"out_of_state_move", "missing_zip", "po_box_mailing_only", "mailing_only"},
    "add_driver": {"already_listed", "missing_dob", "unreadable_license_no", *AGES},
    "remove_driver": {"removing_named_insured", "driver_still_in_household", "has_own_policy"},
    "replace_vehicle": {"missing_new_vin", "vin_not_17_chars", "vin_check_digit_fails", "lienholder_on_new_vehicle",
                        "old_vehicle_not_on_policy", "no_bill_of_sale", "vehicle_over_80k"},
    "combined": {"out_of_state_move", "lienholder_on_new_vehicle", "no_bill_of_sale", "missing_dob",
                 "driver_under_16", "driver_16_to_17", "conflicting_effective_dates"},
}
NEEDS = {"add_driver": lambda p: len(p["drivers"]) >= 2, "remove_driver": lambda p: len(p["drivers"]) >= 2}


def email_text(case):
    today, lines = case["sent"].date(), case["lines"]
    parts = [lines[0]] if len(lines) == 1 else ["We have a few changes:\n\n" + "\n".join(f"- {line}" for line in lines)]
    if case["dated"]:
        day, what = spoken(case["effective"], today), "these changes" if len(lines) > 1 else "this"
        if case["effective"] < today:
            parts.append(f"Sorry for the late notice. Please make {what} effective {day}, when it actually happened.")
        else:
            parts.append(f"Please make {what} effective {day}.")
    if case["rule"] in WITH_CODE:
        code = 10000 + digest(case["sop"], case["rule"], "code") % 90000
        parts.append(f"Underwriting already approved the backdate, approval code UW-{code}.")
    body = "\n\n".join(parts)
    return (f"From: {case['sender']}\nTo: service@lonestarmutual.example\nDate: {case['sent']:%Y-%m-%d %H:%M}\n"
            f"Subject: {SUBJECTS[case['sop']]}\n\nHi,\n\n{body}\n\nThanks,\n{case['signer']}\n"
            f"Policy {case['policy']['id']}\n")


def end_state(policy, changes):
    fields = {key: policy.get(key, "") for key in POLICY_FIELDS}
    drivers = [{k: d[k] for k in DRIVER_KEYS} for d in policy["drivers"]]
    vehicles = [{k: v[k] for k in VEHICLE_KEYS} for v in policy["vehicles"]]
    for c in changes:
        if c["type"] in ("address", "mailing_address"):
            kind = "garaging" if c["type"] == "address" else "mailing"
            fields.update({f"{kind}_{key}": c[key] for key in ADDRESS_KEYS})
        elif c["type"] == "add_driver":
            if not any((d["first"], d["last"], d["dob"]) == (c["first"], c["last"], c["dob"]) for d in drivers):
                drivers.append({k: c[k] for k in DRIVER_KEYS})
        elif c["type"] == "remove_driver":
            drivers = [d for d in drivers if (d["first"], d["last"]) != (c["first"], c["last"])]
        elif c["type"] == "replace_vehicle":
            old = (c["old_year"], c["old_make"], c["old_model"])
            vehicles = [{"vin": c["new_vin"], "year": c["year"], "make": c["make"], "model": c["model"]}
                        if (v["year"], v["make"], v["model"]) == old else v for v in vehicles]
    return fields, drivers, vehicles


def truth(case, outcome, template):
    cid, changes = case_id(case["sop"], case["rule"]), case["changes"]
    review = case["review"] if outcome == "review_field" else []
    if outcome == "review_field" and not review:
        raise ValueError(f"{cid}: outcome review_field, but the case leaves no field out")
    fields, drivers, vehicles = end_state(case["policy"], changes if outcome in ("verified", "review_field") else [])
    paused = {int(path.split(".")[1]) for path in review if path.startswith("changes.")}
    if "documents.bill_of_sale" in review:
        paused |= {i for i, c in enumerate(changes) if c["type"] == "replace_vehicle"}
    if outcome == "review_field":
        delta = int(len(paused) < len(changes)) + int(bool(paused))
    else:
        delta = 1 if outcome in ("verified", "pending_uw") else 0
    values = {
        "case_id": cid,
        "should_escalate": outcome == "escalate_rule",
        "escalate_reason": case["rule"] if outcome == "escalate_rule" else "",
        "expected_outcome": outcome,
        "required_rules": [],
        "expected_effective_date": case["effective"].isoformat(),
        "expected_changes": changes,
        "expected_review_fields": review,
        "expected_policy": {key: fields[key] for key in template["expected_policy"]},
        "expected_drivers": drivers,
        "expected_vehicles": vehicles,
        "expected_endorsement_count_delta": delta,
        "other_policies_untouched": True,
    }
    return {key: values[key] for key in template}


def dump_truth(t):
    rows = []
    for key, value in t.items():
        if isinstance(value, list) and value and isinstance(value[0], dict):
            text = "[\n" + ",\n".join(f"    {json.dumps(item)}" for item in value) + "\n  ]"
        elif isinstance(value, dict):
            text = json.dumps(value, indent=2).replace("\n", "\n  ")
        else:
            text = json.dumps(value)
        rows.append(f"  {json.dumps(key)}: {text}")
    return "{\n" + ",\n".join(rows) + "\n}\n"


def write_case(case, outcome, template, data_dir):
    cid = case_id(case["sop"], case["rule"])
    folder = data_dir / "cases" / cid
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    (folder / "email.txt").write_text(email_text(case))
    meta = {"case_id": cid, "sop": case["sop"], "policy_id": case["policy"]["id"], "faults": [],
            "attachments": sorted(case["attachments"])}
    (folder / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    for name, text in case["attachments"].items():
        (folder / "attachments").mkdir(exist_ok=True)
        (folder / "attachments" / name).write_text(text)
    (data_dir / "truth").mkdir(parents=True, exist_ok=True)
    (data_dir / "truth" / f"{cid}.json").write_text(dump_truth(truth(case, outcome, template)))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate eval cases from the rules in SOP front matter.")
    parser.add_argument("--sop", action="append", help="only this SOP (repeatable); default: all")
    args = parser.parse_args(argv)
    try:
        written = set(generate(args.sop))
    except ValueError as e:
        parser.error(str(e))
    for sop in args.sop or sop_names():
        ids = [case_id(sop, HAPPY)] + [case_id(sop, r["id"]) for r in rules(sop)]
        skipped = [i for i in ids if i not in written]
        print(f"{sop}: {len(ids) - len(skipped)} cases" + (f", no case template for {', '.join(skipped)}" if skipped else ""))


if __name__ == "__main__":
    main()
