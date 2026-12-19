import argparse
import json
import os
import secrets
import socket
import subprocess
import sys
import time
import urllib.request
import zlib
from datetime import datetime, timezone
from pathlib import Path

from evals import score, scripted_agent
from panel import db, faults

ROOT = Path(__file__).resolve().parent.parent
CASES_DIR = ROOT / "data" / "cases"
RUNS_DIR = ROOT / "data" / "runs"
TRACES_DIR = ROOT / "traces"


def parse_case_ids(values):
    ids = [case_id for value in values for case_id in value.replace(",", " ").split()]
    return ids or sorted(path.name for path in CASES_DIR.iterdir() if path.is_dir())


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_for_panel(base_url, proc, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"panel exited with code {proc.returncode}")
        try:
            urllib.request.urlopen(f"{base_url}/login", timeout=1).close()
            return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("panel did not start in time")


def run_cases(case_ids):
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3)
    run_dir = RUNS_DIR / run_id
    run_dir.mkdir(parents=True)
    db_path = run_dir / "panel.db"
    user = f"eval-{secrets.token_hex(4)}"
    password = secrets.token_urlsafe(16)
    port = free_port()
    base_url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "PANEL_DB": str(db_path), "PANEL_USER": user, "PANEL_PASS": password}

    db.reset(db_path)
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "panel.app:app", "--host", "127.0.0.1", "--port", str(port),
         "--log-level", "warning", "--no-access-log"],
        cwd=ROOT,
        env=env,
    )
    results = []
    try:
        wait_for_panel(base_url, proc)
        for case_id in case_ids:
            db.reset(db_path)
            meta = json.loads((CASES_DIR / case_id / "meta.json").read_text())
            faults.set_active(meta.get("faults", []), seed=zlib.crc32(case_id.encode()), db_path=db_path)
            error = ""
            request = scripted_agent.REQUESTS.get(case_id)
            if request is None:
                error = "no scripted request for this case"
            else:
                try:
                    scripted_agent.run(request, base_url, user, password, TRACES_DIR / run_id / f"{case_id}.jsonl")
                except Exception as exc:
                    error = f"{type(exc).__name__}: {exc}"
            result = score.score_case(case_id, db_path)
            if error:
                result["passed"] = False
                result["details"].append(f"agent error: {error}")
            results.append(result)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m evals.run")
    parser.add_argument("--cases", nargs="*", default=[])
    args = parser.parse_args(argv)
    case_ids = parse_case_ids(args.cases)
    for case_id in case_ids:
        if not (CASES_DIR / case_id).is_dir():
            parser.error(f"unknown case {case_id}")

    results = run_cases(case_ids)
    for result in results:
        status = "PASS" if result["passed"] else "FAIL"
        print(f"{result['case_id']} {status} duplicates={result['duplicates']} "
              f"wrong_policy_writes={result['wrong_policy_writes']}")
        for detail in result["details"]:
            print(f"  {detail}")
    passed = sum(result["passed"] for result in results)
    print(f"accuracy {passed}/{len(results)}")
    print(f"duplicates {sum(result['duplicates'] for result in results)}")
    return 0 if results and passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
