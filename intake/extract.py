import base64
import json
import os
import re
from datetime import date
from pathlib import Path

from pydantic import TypeAdapter

from contracts.change_request import Change, ChangeRequest

DEFAULT_MODEL = "claude-sonnet-5-5"
PRICES = {  # USD per million tokens (input, output, cache read, 5-minute cache write)
    "claude-opus-5-5": (4.0, 20.0, 0.20, 5.00),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
}
MAX_TOKENS = 4096
IMAGE_TOKENS = 1600
LOW_CONFIDENCE = 0.4

REQUIRED = {
    "address": ["street", "city", "state", "zip"],
    "add_driver": ["first", "last", "dob", "license_no", "license_state", "relation"],
    "remove_driver": ["first", "last"],
    "replace_vehicle": ["new_vin", "year", "make", "model"],
    "mailing_address": ["street", "city", "state", "zip"],
    "name_correction": ["driver_first", "driver_last", "new_first", "new_last"],
}
OLD_VEHICLE = ["old_vin", "old_year", "old_make", "old_model"]
FIELDS = {
    "address": REQUIRED["address"],
    "add_driver": REQUIRED["add_driver"][:2] + ["suffix"] + REQUIRED["add_driver"][2:],
    "remove_driver": REQUIRED["remove_driver"] + ["reason"],
    "replace_vehicle": OLD_VEHICLE + REQUIRED["replace_vehicle"] + ["has_lienholder"],
    "mailing_address": REQUIRED["mailing_address"],
    "name_correction": REQUIRED["name_correction"] + ["new_suffix"],
}
RELATIONS = ("self", "spouse", "child", "other")
SUFFIXES = {"jr": "Jr.", "sr": "Sr.", "ii": "II", "iii": "III", "iv": "IV", "v": "V"}
SUFFIX_FIELDS = ("suffix", "new_suffix")
APPROVAL_CODE = re.compile(r"UW-\d{5}")

SYSTEM = """You read a customer's email (and any attached images or documents) asking for changes to a personal auto policy, and record it by calling submit_change_request exactly once.

Rules:
- Only use what the email and attachments say. Never guess a value. If a field is not stated or cannot be read, leave it as an empty string (year as 0) and list its path in missing.
- policy_id looks like LSM-1234567. requester_email is the sender's address from the From header.
- effective_date is ISO (YYYY-MM-DD). Resolve relative dates ("next Monday", "the 1st") against the email's Date header. For an address change with no stated date, use the email's date. If several changes have different dates, use the earliest and say so in notes.
- Each change has a type: address, add_driver, remove_driver, replace_vehicle, mailing_address or name_correction. Dates of birth are ISO. State is a 2-letter code. relation is how the driver relates to the sender: self, spouse, child or other. Any stated relationship that isn't self, spouse or child (a parent, sibling, grandparent, roommate, partner…) is other, and that mapping is certain: rate relation's confidence by whether the email or license states the relationship, not by the mapping.
- In replace_vehicle, old_vin, old_year, old_make and old_model describe the vehicle being replaced; new_vin, year, make and model describe the new one. Fill in whatever the email gives about the old vehicle: its VIN, its year, make and model, or both. old_vin takes only a full 17-character VIN; mention a partial VIN in notes. The old vehicle is missing (list changes.<index>.old_vin) only when the email gives neither its VIN nor its year, make and model. A make that follows from the model name counts as stated.
- An address change moves where the vehicles are garaged. A mailing_address change only moves where mail is sent (street, city, state, zip); use it when the sender says the vehicles and household stay where they are.
- add_driver and remove_driver put the driver's name in first and last. add_driver has an optional suffix (Jr., Sr., II, III, IV, V) copied exactly as written on the email or license; leave it empty if there is none.
- name_correction fixes a driver's name already on the policy: driver_first and driver_last are the name now on the policy, new_first, new_last and new_suffix are the corrected name. Leave new_suffix empty if there is none. driver_first, driver_last and the new_ fields are only for name_correction.
- approval_code is an underwriter approval code quoted in the email, in the form UW- followed by 5 digits. Leave it empty if the email has none.
- For a replace_vehicle, set bill_of_sale_attachment to the file name of the attachment that is the bill of sale for the new vehicle, if one is attached; otherwise leave it empty. If there is no such attachment, do not list it in missing.
- confidence maps a field path to a number from 0 to 1 for how sure you are of the value. Paths: "policy_id", "requester_email", "effective_date", and "approval_code", and "changes.<index>.<field>" (index counts from 0 in the order you list the changes). Give a low number for blurry, ambiguous or inferred values.
- Put anything a human should know in notes: a lienholder or loan on a vehicle, a driver under 21, a conflicting request, a sender who is not the policy holder, a P.O. box, a move to another state when the email says the states differ.
- notes hold only facts the email or attachments state. You can't see the policy, so don't guess about it (for example, don't suggest a move might be out of state when the email doesn't say where they live now)."""


class SpendCapExceeded(RuntimeError):
    pass


class Spend:
    def __init__(self, cap=None):
        self.cap = float(os.environ.get("SPEND_CAP_USD", "5")) if cap is None else cap
        self.total = 0.0

    def check(self, model, est_input_tokens):
        worst = cost(model, est_input_tokens, MAX_TOKENS)
        if self.total + worst > self.cap:
            raise SpendCapExceeded(
                f"call could cost ${worst:.4f}; spent ${self.total:.4f} of ${self.cap:.2f} cap"
            )

    def add(self, model, usage):
        self.total += cost(model, usage.input_tokens, usage.output_tokens,
                           getattr(usage, "cache_read_input_tokens", 0) or 0,
                           getattr(usage, "cache_creation_input_tokens", 0) or 0)


def cost(model, input_tokens, output_tokens, cache_read=0, cache_write=0):
    """input_tokens doesn't include cached tokens: cache reads and writes are billed at their own prices."""
    price_in, price_out, price_read, price_write = PRICES.get(model, PRICES[DEFAULT_MODEL])
    total = input_tokens * price_in + output_tokens * price_out + cache_read * price_read + cache_write * price_write
    return total / 1_000_000


def tool_schema():
    str_ = {"type": "string"}
    change = {
        "type": "object",
        "properties": {
            "type": {"type": "string", "enum": list(FIELDS)},
            "street": str_, "city": str_, "state": str_, "zip": str_,
            "first": {"type": "string", "description": "add_driver / remove_driver: the driver's first name"},
            "last": {"type": "string", "description": "add_driver / remove_driver: the driver's last name"},
            "dob": str_,
            "license_no": str_, "license_state": str_,
            "relation": {"type": "string", "enum": [*RELATIONS, ""]},
            "reason": str_, "suffix": str_,
            "driver_first": {"type": "string", "description": "name_correction only: first name now on the policy"},
            "driver_last": {"type": "string", "description": "name_correction only: last name now on the policy"},
            "new_first": str_, "new_last": str_, "new_suffix": str_,
            "old_vin": str_, "old_year": {"type": "integer"}, "old_make": str_, "old_model": str_,
            "new_vin": str_,
            "year": {"type": "integer"}, "make": str_, "model": str_,
            "has_lienholder": {"type": "boolean"},
        },
        "required": ["type"],
    }
    return {
        "name": "submit_change_request",
        "description": "Record the policy changes requested in the email.",
        "input_schema": {
            "type": "object",
            "properties": {
                "policy_id": str_,
                "requester_email": str_,
                "effective_date": str_,
                "changes": {"type": "array", "items": change},
                "confidence": {"type": "object", "additionalProperties": {"type": "number"}},
                "missing": {"type": "array", "items": str_},
                "notes": str_,
                "approval_code": str_,
                "bill_of_sale_attachment": str_,
            },
            "required": ["policy_id", "requester_email", "effective_date", "changes", "confidence", "missing"],
        },
    }


def read_case(case_dir):
    case_dir = Path(case_dir)
    content = [{"type": "text", "text": "Email:\n\n" + (case_dir / "email.txt").read_text()}]
    attachments = case_dir / "attachments"
    for path in sorted(attachments.glob("*")) if attachments.is_dir() else []:
        suffix = path.suffix.lower()
        if suffix in (".png", ".jpg", ".jpeg"):
            media = "image/png" if suffix == ".png" else "image/jpeg"
            data = base64.standard_b64encode(path.read_bytes()).decode()
            content.append({"type": "text", "text": f"Attachment {path.name}:"})
            content.append({"type": "image", "source": {"type": "base64", "media_type": media, "data": data}})
        elif suffix in (".txt", ".md"):
            content.append({"type": "text", "text": f"Attachment {path.name}:\n\n{path.read_text()}"})
    return content


def attachment_paths(case_dir):
    folder = Path(case_dir).resolve() / "attachments"
    paths = sorted(folder.glob("*")) if folder.is_dir() else []
    root = Path(__file__).resolve().parent.parent
    return [str(p.relative_to(root)) if p.is_relative_to(root) else str(p) for p in paths]


def estimate_tokens(content):
    total = len(SYSTEM) // 4 + len(json.dumps(tool_schema())) // 4
    for block in content:
        total += IMAGE_TOKENS if block["type"] == "image" else len(block["text"]) // 4
    return total


def email_date(content):
    match = re.search(r"^Date:\s*(\d{4}-\d{2}-\d{2})", content[0]["text"], re.M)
    return match.group(1) if match else ""


def valid_iso(value):
    try:
        return date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        return False


def vin_ok(vin):
    if not re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", vin):
        return False
    values = {str(i): i for i in range(10)}
    for letters, nums in (("ABCDEFGH", range(1, 9)), ("JKLMN", range(1, 6)), ("P", [7]), ("R", [9]), ("STUVWXYZ", range(2, 10))):
        values.update(zip(letters, nums))
    weights = [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2]
    remainder = sum(values[c] * w for c, w in zip(vin, weights)) % 11
    return vin[8] == ("X" if remainder == 10 else str(remainder))


def normalise_policy_id(raw):
    digits = re.sub(r"\D", "", raw or "")
    return f"LSM-{digits}" if len(digits) == 7 else (raw or "").strip()


def empty_request(case_id, missing, notes=""):
    return ChangeRequest(
        case_id=case_id, policy_id="", requester_email="", effective_date="",
        changes=[], confidence={p: 0.0 for p in missing}, missing=missing, notes=notes,
    )


def find_bill_of_sale(attachments, named=""):
    for path in attachments:
        name = Path(path).name.lower()
        if "bill_of_sale" in name or "bill of sale" in name:
            return path
    named = (named or "").strip()
    return next((p for p in attachments if named and Path(p).name == named), "")


def build_request(case_id, data, sent_date, attachments=()):
    policy_id = normalise_policy_id(data.get("policy_id"))
    effective = (data.get("effective_date") or "").strip()
    raw_changes = [c for c in data.get("changes") or [] if c.get("type") in FIELDS]
    if not effective and sent_date and raw_changes and all(c["type"] == "address" for c in raw_changes):
        effective = sent_date

    given = dict(data.get("confidence") or {})
    confidence = {}
    old_paths = {f"changes.{i}.{name}" for i, c in enumerate(raw_changes) if c["type"] == "replace_vehicle"
                 for name in OLD_VEHICLE}
    missing = [m for m in data.get("missing") or [] if m not in old_paths]
    caps = set()
    latest_year = int((sent_date or date.today().isoformat())[:4]) + 1

    def conf(path, value, bad=False):
        confidence[path] = 0.0 if not value else float(given.get(path, 0.5))
        if not value:
            if path not in missing:
                missing.append(path)
        elif bad:
            caps.add(path)

    conf("policy_id", policy_id, not re.fullmatch(r"LSM-\d{7}", policy_id))
    email = (data.get("requester_email") or "").strip()
    conf("requester_email", email, "@" not in email)
    conf("effective_date", effective, not valid_iso(effective))
    if effective and effective == sent_date:
        confidence["effective_date"] = 1.0  # the request date is always an acceptable default (manual §4.2)

    changes = []
    for i, raw in enumerate(raw_changes):
        kind = raw["type"]
        if kind in ("add_driver", "remove_driver"):
            for name in ("first", "last"):
                misplaced = f"driver_{name}"
                if not (raw.get(name) or "").strip() and (raw.get(misplaced) or "").strip():
                    raw = {**raw, name: raw[misplaced]}
                    given.setdefault(f"changes.{i}.{name}", given.get(f"changes.{i}.{misplaced}", 0.5))
                    if f"changes.{i}.{name}" in missing:
                        missing.remove(f"changes.{i}.{name}")
        fields = {}
        for name in FIELDS[kind]:
            value = raw.get(name)
            if name == "year":
                value = int(value) if str(value or "").isdigit() else 0
            elif name == "old_year":
                value = int(value) if str(value or "").isdigit() and int(value) else None
            elif name == "has_lienholder":
                value = bool(value)
            else:
                value = (value or "").strip() if isinstance(value, str) or value is None else str(value)
            if name in ("state", "license_state", "old_vin", "new_vin"):
                value = value.upper()
            suffix_bad = False
            if name in SUFFIX_FIELDS and value:
                canon = SUFFIXES.get(re.sub(r"[.\s]", "", value).lower())
                suffix_bad = canon is None
                value = canon or value
            if name == "relation" and value not in RELATIONS:
                value = "" if not value else "other"
            fields[name] = value
            path = f"changes.{i}.{name}"
            if name in REQUIRED[kind]:
                bad = (
                    (name in ("state", "license_state") and not re.fullmatch(r"[A-Z]{2}", value))
                    or (name == "zip" and not re.fullmatch(r"\d{5}", value))
                    or (name == "dob" and not valid_iso(value))
                    or (name == "new_vin" and not vin_ok(value))
                    or (name == "year" and not 1900 <= value <= 2100)
                )
                conf(path, value, bad)
            elif name in OLD_VEHICLE:
                if value:
                    bad = (name == "old_vin" and not vin_ok(value)) or (
                        name == "old_year" and not 1980 <= value <= latest_year
                    )
                    conf(path, value, bad)
            elif name in SUFFIX_FIELDS and value:
                conf(path, value, suffix_bad)
            elif path in given:
                confidence[path] = float(given[path])
        if kind == "replace_vehicle" and not (
            fields["old_vin"] or (fields["old_year"] and fields["old_make"] and fields["old_model"])
        ):
            conf(f"changes.{i}.old_vin", "")
        changes.append(TypeAdapter(Change).validate_python({"type": kind, **fields}))

    code = (data.get("approval_code") or "").strip().upper()
    notes = data.get("notes") or ""
    if code and not APPROVAL_CODE.fullmatch(code):
        notes = f"{notes}\n" if notes else notes
        notes += f"Unrecognised approval code in email: {code}"
        code = ""
        confidence["approval_code"] = 0.0
    else:
        confidence["approval_code"] = float(given.get("approval_code", 0.5 if code else 1.0))

    documents = {}
    if any(c.type == "replace_vehicle" for c in changes):
        bill = find_bill_of_sale(attachments, data.get("bill_of_sale_attachment"))
        missing = [m for m in missing if m != "documents.bill_of_sale"]
        if bill:
            documents["bill_of_sale"] = bill
        else:
            missing.append("documents.bill_of_sale")

    for path in caps:
        confidence[path] = min(confidence[path], LOW_CONFIDENCE)
    for path in missing:
        confidence[path] = 0.0

    return ChangeRequest(
        case_id=case_id, policy_id=policy_id, requester_email=email, effective_date=effective,
        changes=changes, confidence=confidence, missing=missing, notes=notes,
        approval_code=code, documents=documents,
    )


def extract(case_dir, client=None, spend=None, dry_run=None, model=None):
    case_dir = Path(case_dir)
    case_id = case_dir.name
    if dry_run is None:
        dry_run = os.environ.get("INTAKE_DRY_RUN") == "1"
    if dry_run:
        return empty_request(case_id, ["policy_id", "requester_email", "effective_date"], "dry run")

    model = model or os.environ.get("WORKER_MODEL", DEFAULT_MODEL)
    spend = spend or Spend()
    content = read_case(case_dir)
    spend.check(model, estimate_tokens(content))
    if client is None:
        import anthropic

        client = anthropic.Anthropic()
    response = client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        system=SYSTEM,
        tools=[tool_schema()],
        tool_choice={"type": "auto"},
        messages=[{"role": "user", "content": content}],
    )
    spend.add(model, response.usage)
    data = next((b.input for b in response.content if b.type == "tool_use"), {})
    return build_request(case_id, data, email_date(content), attachment_paths(case_dir))


def needs_review(request, bar=None):
    if bar is None:
        bar = float(os.environ.get("CONFIDENCE_BAR", "0.85"))
    paths = list(request.missing)
    paths += [p for p, c in request.confidence.items() if c < bar and p not in paths]
    return paths
