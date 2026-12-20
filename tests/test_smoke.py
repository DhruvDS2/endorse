import json
import time

from evals import run


def test_c0001_end_to_end(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(run, "TRACES_DIR", tmp_path / "traces")
    monkeypatch.setattr(run, "RUNS_DIR", tmp_path / "runs")
    start = time.monotonic()
    code = run.main(["--cases", "C-0001"])
    lines = capsys.readouterr().out.splitlines()
    assert code == 0, lines
    assert "accuracy 1/1" in lines
    assert "duplicates 0" in lines
    assert time.monotonic() - start < 60

    [path] = (tmp_path / "results").glob("*.json")
    [r] = json.loads(path.read_text())["runs"]
    assert r["status"] == "done" and r["completed"]
    assert r["steps"] == 13
    assert list((tmp_path / "traces").glob("*/scripted/none/C-0001.jsonl"))
