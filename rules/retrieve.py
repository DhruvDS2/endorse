"""Finds the servicing-manual sections that decide a change request. Pure: no LLM, no network.

    retrieve(change_request, k=3, state="TX", today="2026-12-11")

Queries per change are built from its type, the policy's garaging state (and the new state for an address), the
added driver's age, the effective-date offset from today and the replacement vehicle's table value. Each query is
ranked by BM25 and by embedding cosine; all the rankings are fused with reciprocal-rank fusion.
"""
import re
import sqlite3
from contextlib import closing
from datetime import date

from panel.rating import age_on, vehicle_value

RRF_K = 60
DEPTH = 50
STATE_NAMES = {"TX": "Texas", "OK": "Oklahoma", "LA": "Louisiana", "AR": "Arkansas", "NM": "New Mexico"}
TYPE_WORDS = {
    "address": "garaging address change, the insured moved",
    "mailing_address": "mailing address change",
    "add_driver": "add a driver",
    "remove_driver": "remove a driver",
    "replace_vehicle": "vehicle replacement, replace a vehicle",
    "name_correction": "name correction, suffix",
}
VALUE_BANDS = (80_000, 50_000)
NUMBER_WORDS = {15: "fifteen", 16: "sixteen", 17: "seventeen", 18: "eighteen", 19: "nineteen", 20: "twenty"}
STOPWORDS = {"a", "an", "the", "and", "or", "of", "to", "in", "on", "is", "it", "for", "by", "as", "at", "be"}


def as_date(value):
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def state_words(code):
    return f"{STATE_NAMES[code]} {code}" if code in STATE_NAMES else code


def address_words(change, state):
    new = change.get("state", "").upper()
    place = f"{change.get('city', '')} {state_words(new)} {change.get('zip', '')}".strip()
    if not state or not new or new == state:
        return f"new address {place}"
    if change["type"] == "address":
        return f"move to {place}, out-of-state move to another state"
    return f"mailing address in {place}, another state outside {STATE_NAMES.get(state, state)}"


def driver_words(change, on):
    born = as_date(change.get("dob"))
    if not born or not on:
        return ""
    age = age_on(born.isoformat(), on.isoformat())
    words = f"driver age {age}" + (f" {NUMBER_WORDS[age]}-year-old" if age in NUMBER_WORDS else "")
    if age < 16:
        return words + ", under 16"
    if age < 18:
        return words + ", 16 or 17 youthful driver, underwriting referral"
    if age < 21:
        return words + ", youthful driver 18 to 20"
    return words


def vehicle_words(change):
    try:
        value = vehicle_value(change["year"], change["make"], change["model"]) / 100
    except (KeyError, TypeError, ValueError):
        return ""
    words = f"new vehicle {change['year']} {change['make']} {change['model']}, table value ${value:,.0f}"
    band = next((b for b in VALUE_BANDS if value > b), None)
    if band:
        words += f", valued over ${band:,}" + (", underwriting referral" if band == VALUE_BANDS[0] else "")
    return words


def date_words(effective, today, approval_code):
    if not effective or not today:
        return ""
    days = (effective - today).days
    if days < 0:
        code = "with approval code" if approval_code else "approval code"
        return (f"backdated {-days} days before the request date, {code}"
                + (", backdated more than 30 days" if days < -30 else ""))
    if days > 0:
        return (f"future-dated {days} days after the request date"
                + (", more than 30 days in the future" if days > 30 else ""))
    return "effective on the request date"


def queries(change_request, state=None, today=None):
    """Two search queries per change: one general, one for the garaging state's supplement."""
    req = change_request.model_dump() if hasattr(change_request, "model_dump") else dict(change_request)
    state = (state or "").upper()
    today, effective = as_date(today), as_date(req.get("effective_date"))
    out = []
    for change in req.get("changes") or []:
        kind = change.get("type", "")
        parts = [TYPE_WORDS.get(kind, kind.replace("_", " "))]
        if kind in ("address", "mailing_address"):
            parts.append(address_words(change, state))
        if kind == "add_driver":
            parts.append(driver_words(change, effective or today))
        if kind == "replace_vehicle":
            parts.append(vehicle_words(change))
        parts.append(date_words(effective, today, req.get("approval_code")))
        general = ", ".join(p for p in parts if p)
        out.append(general)
        if state:
            out.append(f"{state_words(state)} policy, {general}")
    return out


def match_expression(query):
    tokens = dict.fromkeys(t for t in re.findall(r"\w+", query.lower()) if t not in STOPWORDS)
    return " OR ".join(f'"{t}"' for t in tokens)


def bm25_ranking(conn, query):
    expression = match_expression(query)
    if not expression:
        return []
    rows = conn.execute("SELECT rowid FROM sections_fts WHERE sections_fts MATCH ? "
                        "ORDER BY bm25(sections_fts, 3.0, 1.0), rowid LIMIT ?", (expression, DEPTH))
    return [r[0] for r in rows]


def dense_ranking(vectors, query_vector):
    scores = [(sum(a * b for a, b in zip(vector, query_vector)), rowid) for rowid, vector in vectors]
    return [rowid for _, rowid in sorted(scores, key=lambda s: (-s[0], s[1]))[:DEPTH]]


def fuse(rankings, k=RRF_K):
    """Reciprocal-rank fusion: {rowid: score}."""
    scores = {}
    for ranking in rankings:
        for rank, rowid in enumerate(ranking, start=1):
            scores[rowid] = scores.get(rowid, 0.0) + 1.0 / (k + rank)
    return scores


def retrieve(change_request, k=3, *, state=None, today=None):
    """The k manual sections most relevant to the request: [{section_id, title, text, score}]."""
    from rules import index

    texts = queries(change_request, state, today)
    if not texts:
        return []
    enc = index.encoder()
    index.ensure(enc=enc)
    with closing(sqlite3.connect(index.DB)) as conn:
        rankings = [bm25_ranking(conn, q) for q in texts]
        vectors = [(rowid, index.from_blob(blob)) for rowid, blob in
                   conn.execute("SELECT id, embedding FROM sections WHERE embedding IS NOT NULL ORDER BY id")]
        if enc and vectors:
            rankings += [dense_ranking(vectors, qv) for qv in enc.encode(texts, query=True)]
        scores = fuse(rankings)
        top = sorted(scores.items(), key=lambda s: (-s[1], s[0]))[:k]
        rows = {r[0]: r[1:] for r in conn.execute(
            f"SELECT id, section_id, title, text FROM sections WHERE id IN ({','.join('?' * len(top))})",
            [rowid for rowid, _ in top])} if top else {}
    return [{"section_id": rows[rowid][0], "title": rows[rowid][1], "text": rows[rowid][2], "score": round(score, 6)}
            for rowid, score in top]
