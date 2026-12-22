import pytest

from evals import retrieval_eval
from rules import index
from tests.fake_encoder import FakeEncoder

BURIED = [f"C-{n:04d}" for n in range(58, 64)]


@pytest.fixture
def fake_index(tmp_path, monkeypatch):
    monkeypatch.setattr(index, "DB", tmp_path / "rules_index.db")
    monkeypatch.setattr(index, "encoder", FakeEncoder)


def test_evaluates_every_case_with_required_rules(fake_index):
    rows = retrieval_eval.evaluate()
    assert [r["case_id"] for r in rows] == BURIED
    assert {r["split"] for r in rows} == {"dev", "test"}
    assert all(len(r["retrieved"]) == 3 and r["required"] for r in rows)
    assert all(r["hit"] for r in rows), [r for r in rows if not r["hit"]]


def test_request_carries_only_request_fields():
    truth = {"expected_effective_date": "2026-12-15", "expected_changes": [{"type": "address"}],
             "expected_outcome": "verified", "required_rules": ["§9.5.4"], "escalate_reason": ""}
    assert retrieval_eval.request_from_truth("C-0063", truth, "LSM-1") == {
        "case_id": "C-0063", "policy_id": "LSM-1", "effective_date": "2026-12-15", "changes": [{"type": "address"}]}


def test_main_prints_recall(fake_index, capsys):
    rows = retrieval_eval.main(["--cases", "C-0058", "C-0063"])
    out = capsys.readouterr().out
    assert [r["case_id"] for r in rows] == ["C-0058", "C-0063"]
    assert "retrieval recall@3: 2/2 (100%)" in out and "dev: 1/1" in out and "test: 1/1" in out
