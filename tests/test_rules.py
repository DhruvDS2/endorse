import math
import re
import sqlite3
import zlib
from contextlib import closing

import pytest

from rules import index, retrieve
from rules.retrieve import fuse, queries


class FakeEncoder:
    """Hashed bag of word stems: deterministic, offline, good enough to rank."""
    name = "fake-hash-128"
    stopwords = {"a", "an", "the", "and", "or", "of", "to", "in", "on", "is", "it", "for", "by", "as", "at", "be",
                 "that", "this", "with", "not", "no", "are"}

    def encode(self, texts, query=False):
        out = []
        for text in texts:
            vector = [0.0] * 128
            for word in re.findall(r"\w+", text.lower()):
                if word not in self.stopwords:
                    vector[zlib.crc32(word[:5].encode()) % 128] += 1.0
            norm = math.sqrt(sum(x * x for x in vector)) or 1.0
            out.append([x / norm for x in vector])
        return out


@pytest.fixture
def fake_index(tmp_path, monkeypatch):
    monkeypatch.setattr(index, "DB", tmp_path / "rules_index.db")
    monkeypatch.setattr(index, "encoder", FakeEncoder)
    return tmp_path / "rules_index.db"


@pytest.fixture
def no_encoder(tmp_path, monkeypatch):
    monkeypatch.setattr(index, "DB", tmp_path / "rules_index.db")
    monkeypatch.setattr(index, "encoder", lambda: None)


def ids(results):
    return [r["section_id"] for r in results]


def request(effective, *changes, approval_code=""):
    return {"case_id": "C-T", "policy_id": "LSM-1", "requester_email": "a@b.example", "effective_date": effective,
            "approval_code": approval_code, "changes": list(changes)}


TX_BACKDATED_SWAP = (request("2026-12-04", {"type": "replace_vehicle", "old_vin": "", "new_vin": "JTMW1RFV5RD000001",
                                            "year": 2024, "make": "Toyota", "model": "RAV4"}, approval_code="UW-31877"),
                     "TX", "2026-12-14", "§9.1.4")
OK_FUTURE_MOVE = (request("2026-12-29", {"type": "address", "street": "1 Elm St", "city": "Edmond", "state": "OK",
                                         "zip": "73013"}), "OK", "2026-12-08", "§9.2.3")
LA_MAIL_AWAY = (request("2026-12-10", {"type": "mailing_address", "street": "1 Elm St", "city": "Jackson",
                                       "state": "MS", "zip": "39211"}), "LA", "2026-12-10", "§9.3.4")
LA_PRICEY_SWAP = (request("2026-12-12", {"type": "replace_vehicle", "old_vin": "", "new_vin": "7SAYGDEE0TF000001",
                                         "year": 2026, "make": "Tesla", "model": "Model Y"}), "LA", "2026-12-10", "§9.3.5")
AR_SIXTEEN = (request("2026-12-12", {"type": "add_driver", "first": "Ava", "last": "Hale", "dob": "2010-05-02",
                                     "license_no": "912345678", "license_state": "AR", "relation": "other"}),
              "AR", "2026-12-10", "§9.4.3")
NM_TO_EL_PASO = (request("2026-12-15", {"type": "address", "street": "1 Mesa St", "city": "El Paso", "state": "TX",
                                        "zip": "79912"}), "NM", "2026-12-10", "§9.5.4")
FEATURE_CASES = [TX_BACKDATED_SWAP, OK_FUTURE_MOVE, LA_MAIL_AWAY, LA_PRICEY_SWAP, AR_SIXTEEN, NM_TO_EL_PASO]


def test_split_keeps_ids_titles_and_bodies():
    text = ("# Manual\n\n## §1 Scope\n\nIntro.\n\n### §1.1 Purpose\n\nWhy.\n\n---\n\n## §9 States\n\n"
            "### §9.1 Texas\n\n#### §9.1.4 Texas swaps: seven days\n\nAt most 7 days.\n")
    assert index.split(text) == [("§1", "Scope", "Intro."), ("§1.1", "Purpose", "Why."),
                                 ("§9.1.4", "Texas swaps: seven days", "At most 7 days.")]
    assert index.context("§9.1.4", "Texas swaps: seven days", index.titles(text)) == \
        "States / Texas / Texas swaps: seven days"


def test_split_real_manual():
    sections = index.split(index.MANUAL.read_text())
    found = {sid: title for sid, title, _ in sections}
    assert len(found) == len(sections) > 100
    assert found["§4.4"] == "Backdated changes and approval codes"
    assert found["§9.1.4"].startswith("Texas vehicle replacements")
    assert {"§1.1", "§9", "§9.5.4"} <= set(found) and "§1" not in found


def test_bm25_finds_an_obvious_section(no_encoder):
    results = retrieve(request("2026-12-10", {"type": "name_correction", "driver_first": "Landon",
                                              "driver_last": "Flanagan", "new_first": "Landon",
                                              "new_last": "Flanagan", "new_suffix": "Jr."}), state="TX")
    assert ids(results)[0].startswith("§7.")
    assert set(results[0]) == {"section_id", "title", "text", "score"}


def test_fusion_order():
    scores = fuse([[1, 2, 3], [3, 2, 4], [2]], k=60)
    assert sorted(scores, key=lambda r: -scores[r]) == [2, 3, 1, 4]
    assert scores[2] == pytest.approx(1 / 62 + 1 / 62 + 1 / 61)


@pytest.mark.parametrize("case", FEATURE_CASES, ids=lambda c: c[3])
def test_each_feature_pulls_its_section(fake_index, case):
    req, state, today, want = case
    assert want in ids(retrieve(req, k=3, state=state, today=today))


def test_query_features():
    general, texas = queries(*TX_BACKDATED_SWAP[:3])
    assert texas.startswith("Texas TX policy, ") and texas.endswith(general)
    assert "backdated 10 days" in general and "with approval code" in general and "$21,675" in general
    assert "driver age 16" in queries(*AR_SIXTEEN[:3])[0]
    assert "future-dated 21 days" in queries(*OK_FUTURE_MOVE[:3])[0]
    assert "out-of-state move" in queries(*NM_TO_EL_PASO[:3])[0]
    assert "outside Louisiana" in queries(*LA_MAIL_AWAY[:3])[0]
    over = request("2026-12-12", {"type": "replace_vehicle", "old_vin": "", "new_vin": "X", "year": 2026,
                                  "make": "Porsche", "model": "Cayenne"})
    assert "valued over $80,000, underwriting referral" in queries(over, "TX", "2026-12-12")[0]
    assert "valued over $50,000" in queries(*LA_PRICEY_SWAP[:3])[0]
    assert "valued" not in general
    assert "more than 30 days in the future" in queries(request("2027-01-30", OK_FUTURE_MOVE[0]["changes"][0]),
                                                        "OK", "2026-12-16")[0]


def test_bm25_only_fallback(no_encoder):
    for req, state, today, want in FEATURE_CASES:
        assert want in ids(retrieve(req, k=3, state=state, today=today))
    with closing(sqlite3.connect(index.DB)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM sections WHERE embedding IS NOT NULL").fetchone()[0] == 0


def test_encoder_failure_warns_and_returns_none(monkeypatch):
    def broken(*args, **kwargs):
        raise OSError("model not in cache")

    monkeypatch.setattr(index, "BgeEncoder", broken)
    monkeypatch.setattr(index, "_encoder", None)
    monkeypatch.setattr(index, "_encoder_tried", False)
    with pytest.warns(UserWarning, match="BM25 only"):
        assert index.encoder() is None


def test_embeddings_are_float32_blobs(fake_index):
    index.ensure(enc=FakeEncoder())
    with closing(sqlite3.connect(fake_index)) as conn:
        blob = conn.execute("SELECT embedding FROM sections LIMIT 1").fetchone()[0]
    assert len(blob) == 128 * 4
    assert sum(x * x for x in index.from_blob(blob)) == pytest.approx(1.0, abs=1e-5)


def test_index_rebuilds_only_when_the_manual_changes(tmp_path):
    manual, db = tmp_path / "manual.md", tmp_path / "rules.db"
    manual.write_text("## §1 Scope\n\nPersonal auto only.\n")
    assert index.ensure(manual, db, FakeEncoder()) is True
    assert index.ensure(manual, db, FakeEncoder()) is False
    assert index.ensure(manual, db, None) is False
    manual.write_text("## §1 Scope\n\nPersonal auto only.\n\n## §2 Requests\n\nOnly the named insured.\n")
    assert index.ensure(manual, db, FakeEncoder()) is True
    with closing(sqlite3.connect(db)) as conn:
        assert [r[0] for r in conn.execute("SELECT section_id FROM sections ORDER BY id")] == ["§1", "§2"]


def test_index_is_built_on_first_use(fake_index):
    assert not fake_index.exists()
    retrieve(*NM_TO_EL_PASO[:1], state="NM", today="2026-12-10")
    assert fake_index.exists()


def test_retrieve_is_deterministic(fake_index):
    req, state, today, _ = LA_PRICEY_SWAP
    first = retrieve(req, k=5, state=state, today=today)
    assert first == retrieve(req, k=5, state=state, today=today)
    assert [r["score"] for r in first] == sorted((r["score"] for r in first), reverse=True)


def test_empty_request_returns_nothing(no_encoder):
    assert retrieve(request("2026-12-10"), state="TX") == []
