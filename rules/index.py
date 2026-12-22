"""Splits the servicing manual into numbered sections and indexes them in SQLite.

    uv run python -m rules.index

Each section is one row: an FTS5 entry for BM25 and a bge-small embedding stored as a float32 BLOB. The index is
rebuilt only when the manual's hash (or the encoder) changes. Building may download the model into the default
Hugging Face cache; retrieval never does.
"""
import hashlib
import os
import re
import sqlite3
import sys
import warnings
from array import array
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANUAL = ROOT / "data" / "manual" / "servicing_manual.md"
DB = ROOT / "data" / "rules_index.db"
MODEL = "BAAI/bge-small-en-v1.5"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

HEADING = re.compile(r"^#{2,4} (§\d+(?:\.\d+)*) (.+)$", re.M)

_encoder = None
_encoder_tried = False


class BgeEncoder:
    name = MODEL

    def __init__(self, local_only=True):
        from sentence_transformers import SentenceTransformer
        from transformers.utils import logging as hf_logging

        hf_logging.disable_progress_bar()
        self.model = SentenceTransformer(MODEL, device="cpu", local_files_only=local_only)

    def encode(self, texts, query=False):
        texts = [QUERY_PREFIX + t for t in texts] if query else list(texts)
        return self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False).tolist()


def encoder():
    """The cached local encoder, or None (with a warning) when the model isn't in the local cache."""
    global _encoder, _encoder_tried
    if not _encoder_tried:
        _encoder_tried = True
        try:
            _encoder = BgeEncoder()
        except Exception as e:
            warnings.warn(f"rules: embeddings unavailable ({type(e).__name__}: {e}); using BM25 only. "
                          "Run `make rules-index` to download the model.")
    return _encoder


def split(text):
    """[(section_id, title, body)] for every numbered heading, in manual order. Empty sections are skipped."""
    found = list(HEADING.finditer(text))
    sections = []
    for i, m in enumerate(found):
        end = found[i + 1].start() if i + 1 < len(found) else len(text)
        body = text[m.end():end].strip().removesuffix("---").strip()
        if body:
            sections.append((m.group(1), m.group(2).strip(), body))
    return sections


def titles(text):
    return {m.group(1): m.group(2).strip() for m in HEADING.finditer(text)}


def context(section_id, title, all_titles):
    """The heading path used for search, e.g. "State Supplements / Texas / Texas vehicle replacements…"."""
    parts = section_id[1:].split(".")
    parents = [all_titles.get("§" + ".".join(parts[:n]), "") for n in range(1, len(parts))]
    return " / ".join([p for p in parents if p] + [title])


def to_blob(vector):
    return array("f", vector).tobytes()


def from_blob(blob):
    return array("f", blob)


def manual_hash(text):
    return hashlib.sha256(text.encode()).hexdigest()


def stored(db):
    try:
        with closing(sqlite3.connect(db)) as conn:
            return dict(conn.execute("SELECT key, value FROM meta"))
    except sqlite3.Error:
        return {}


def build(manual=None, db=None, enc=None):
    """Writes a fresh index for the manual and returns the number of sections."""
    manual, db = Path(manual or MANUAL), Path(db or DB)
    text = manual.read_text()
    sections = split(text)
    names = titles(text)
    search_text = [f"{context(sid, title, names)}\n{body}" for sid, title, body in sections]
    vectors = enc.encode(search_text) if enc else [None] * len(sections)

    tmp = db.with_name(f"{db.name}.{os.getpid()}.tmp")
    tmp.unlink(missing_ok=True)
    conn = sqlite3.connect(tmp)
    try:
        conn.executescript("""
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE sections (id INTEGER PRIMARY KEY, section_id TEXT, title TEXT, text TEXT, embedding BLOB);
            CREATE VIRTUAL TABLE sections_fts USING fts5(heading, body, tokenize = 'porter unicode61');
        """)
        for i, ((sid, title, body), vector) in enumerate(zip(sections, vectors), start=1):
            conn.execute("INSERT INTO sections VALUES (?, ?, ?, ?, ?)",
                         (i, sid, title, body, to_blob(vector) if vector is not None else None))
            conn.execute("INSERT INTO sections_fts (rowid, heading, body) VALUES (?, ?, ?)",
                         (i, context(sid, title, names), body))
        conn.executemany("INSERT INTO meta VALUES (?, ?)",
                         [("manual_sha256", manual_hash(text)), ("encoder", enc.name if enc else "")])
        conn.commit()
    finally:
        conn.close()
    db.parent.mkdir(parents=True, exist_ok=True)
    os.replace(tmp, db)
    return len(sections)


def ensure(manual=None, db=None, enc=None):
    """Builds the index when it's missing, the manual changed, or embeddings became available. True if rebuilt."""
    manual, db = Path(manual or MANUAL), Path(db or DB)
    meta = stored(db) if db.exists() else {}
    fresh = meta.get("manual_sha256") == manual_hash(manual.read_text())
    if fresh and (enc is None or meta.get("encoder") == enc.name):
        return False
    build(manual, db, enc)
    return True


def main():
    try:
        enc = BgeEncoder(local_only=False)
    except Exception as e:
        print(f"could not load {MODEL} ({type(e).__name__}: {e}); building a BM25-only index", file=sys.stderr)
        enc = None
    rebuilt = ensure(enc=enc)
    meta = stored(DB)
    with closing(sqlite3.connect(DB)) as conn:
        count = conn.execute("SELECT COUNT(*) FROM sections").fetchone()[0]
    words = len(MANUAL.read_text().split())
    state = "rebuilt" if rebuilt else "up to date"
    print(f"{DB.relative_to(ROOT)}: {state}, {count} sections, {words} words, "
          f"encoder {meta.get('encoder') or 'none (BM25 only)'}")


if __name__ == "__main__":
    main()
