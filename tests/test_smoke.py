import time

from evals import run


def test_c0001_end_to_end(capsys):
    start = time.monotonic()
    code = run.main(["--cases", "C-0001"])
    lines = capsys.readouterr().out.splitlines()
    assert code == 0, lines
    assert "accuracy 1/1" in lines
    assert "duplicates 0" in lines
    assert time.monotonic() - start < 60
