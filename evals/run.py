import argparse
import importlib
import json
import multiprocessing
import os
import re
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from contracts.agent import Outcome, Panel
from contracts.change_request import ChangeRequest
from evals import score
from evals.intake_report import split_of
from intake.extract import Spend, SpendCapExceeded, extract
from panel import db, faults

ROOT = Path(__file__).resolve().parent.parent
CASES_DIR = ROOT / "data" / "cases"
RUNS_DIR = ROOT / "data" / "runs"
TRACES_DIR = ROOT / "traces"
RESULTS_DIR = ROOT / "results"

AGENTS = {"scripted": "evals.scripted_agent", "baseline": "agent.baseline", "endorse": "agent.loop"}
CONDITIONS = ("none", "slow", "popup", "timeout", "false_fail", "stale")
OVERALL = ("Accuracy", "Completion", "Duplicate writes", "Wrong-policy writes", "Escalation precision", "$/case")
PER_FAULT = ("Escalation recall", "Review recall", "Steps", "Time")
PANEL_START = threading.Lock()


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


@contextmanager
def panel(db_path):
    user = f"eval-{secrets.token_hex(4)}"
    password = secrets.token_urlsafe(16)
    env = {**os.environ, "PANEL_DB": str(db_path), "PANEL_USER": user, "PANEL_PASS": password}
    proc = None
    try:
        # One start at a time, so two panels never pick the same free port.
        with PANEL_START:
            port = free_port()
            proc = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "panel.app:app", "--host", "127.0.0.1", "--port", str(port),
                 "--log-level", "warning", "--no-access-log"],
                cwd=ROOT,
                env=env,
            )
            wait_for_panel(f"http://127.0.0.1:{port}", proc)
        yield Panel(base_url=f"http://127.0.0.1:{port}", user=user, password=password)
    finally:
        if proc:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def agent_child(module_name, request, panel, model, trace_path, conn):
    os.setpgrp()  # the runner kills this group, browser included

    def ask_human(paths):
        conn.send(("ask", list(paths)))
        return conn.recv()

    try:
        outcome = importlib.import_module(module_name).run_case(request, panel, model, Path(trace_path), ask_human)
        conn.send(("outcome", Outcome.model_validate(outcome).model_dump()))
    except Exception as exc:
        conn.send(("crash", f"{type(exc).__name__}: {(str(exc).splitlines() or [''])[0]}"))


def run_agent(module_name, request, panel, model, trace_path, timeout):
    """Runs run_case in a child process and answers its ask_human calls from truth.
    Returns (outcome or None, paths asked, status, error)."""
    ctx = multiprocessing.get_context("spawn")
    conn, child_conn = ctx.Pipe()
    proc = ctx.Process(
        target=agent_child, args=(module_name, request, panel, model, str(trace_path), child_conn), daemon=True
    )
    proc.start()
    child_conn.close()
    asked = []
    deadline = time.monotonic() + timeout
    finished = False
    try:
        while True:
            left = deadline - time.monotonic()
            if left <= 0 or not conn.poll(left):
                return None, asked, "timeout", f"killed after {timeout:g}s"
            try:
                kind, payload = conn.recv()
            except EOFError:
                proc.join(5)
                return None, asked, "crash", f"agent exited with code {proc.exitcode}"
            if kind == "ask":
                asked.extend(payload)
                conn.send(score.human_answer(request.case_id, payload))
            elif kind == "outcome":
                finished = True
                outcome = Outcome(**payload)
                return outcome, asked, outcome.status, outcome.reason if outcome.status == "error" else ""
            else:
                return None, asked, "crash", payload
    finally:
        conn.close()
        if finished:
            proc.join(10)
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        if proc.is_alive():
            proc.kill()
        proc.join()


def run_one(run_id, agent, module_name, model, request, fault, timeout):
    case_id = request.case_id
    db_path = RUNS_DIR / run_id / "db" / fault / f"{case_id}.db"
    trace_path = TRACES_DIR / run_id / agent / fault / f"{case_id}.jsonl"
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    db.reset(db_path)
    before = score.policy_snapshot(case_id, db_path)
    with panel(db_path) as p:
        faults.set_active([] if fault == "none" else [fault], seed=zlib.crc32(case_id.encode()), db_path=db_path)
        start = time.monotonic()
        outcome, asked, status, error = run_agent(module_name, request, p, model, trace_path, timeout)
        seconds = time.monotonic() - start
    result = score.score_case(case_id, db_path, outcome, asked, trace_path)
    if error:
        result["details"].append(f"{status}: {error}")
    return {
        **result,
        "fault": fault,
        "status": status,
        "reason": outcome.reason if outcome else error,
        "asked": asked,
        "seconds": round(seconds, 2),
        "trace": shown(trace_path),
        "policy_before": before,
        "policy_after": score.policy_snapshot(case_id, db_path),
    }


def shown(path):
    return str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path)


def run_intake(case_ids, out):
    out.mkdir(parents=True, exist_ok=True)
    spend = Spend()
    requests = {}
    for case_id in case_ids:
        try:
            requests[case_id] = extract(CASES_DIR / case_id, spend=spend)
        except SpendCapExceeded as exc:
            print(f"intake stopped at {case_id} after ${spend.total:.4f}: {exc}", file=sys.stderr)
            return None, spend.total
        (out / f"{case_id}.json").write_text(requests[case_id].model_dump_json(indent=2))
    print(f"intake ${spend.total:.4f} for {len(case_ids)} cases -> {shown(out)}")
    return requests, spend.total


def load_requests(case_ids, folder):
    missing = [case_id for case_id in case_ids if not (folder / f"{case_id}.json").exists()]
    if missing:
        print(f"no request for {', '.join(missing)} in {folder}", file=sys.stderr)
        return None
    return {case_id: ChangeRequest.model_validate_json((folder / f"{case_id}.json").read_text()) for case_id in case_ids}


def git_sha():
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def agent_label(agent, model):
    if agent == "baseline":
        return "v0 naive loop (baseline)"
    if agent == "endorse":
        match = re.fullmatch(r"claude-([a-z]+)-(\d+)-(\d+)", model)
        return "Endorse · " + (f"{match[1].title()} {match[2]}.{match[3]}" if match else model)
    return "Scripted"


def frac(num, den):
    return f"{num}/{den} ({num / den:.0%})" if den else "–"


def overall_cells(agg):
    return [
        frac(agg["accurate"], agg["runs"]),
        frac(agg["completed"], agg["runs"]),
        str(agg["duplicates"]),
        str(agg["wrong_policy_writes"]),
        frac(agg["escalated_correctly"], agg["escalated"]),
        f"${agg['cost_per_case']:.3f}" if agg["runs"] else "–",
    ]


def table(header, rows):
    return [
        "| " + " | ".join(header) + " |",
        "|" + "---|" * len(header),
        *("| " + " | ".join(row) + " |" for row in rows),
    ]


def markdown(config, aggregates):
    label = agent_label(config["agent"], config["model"])
    lines = [
        f"# Eval {config['run_id']}",
        "",
        f"{label} · model {config['model'] or '–'} · faults {', '.join(config['faults'])} · "
        f"{len(config['cases'])} cases ({config['split']}) · git {config['git_sha'][:7] or '–'}",
    ]
    if config["intake_cost_usd"]:
        lines.append(f"Intake cost ${config['intake_cost_usd']:.4f}, not included in $/case.")
    lines += ["", *table(("Agent", *OVERALL), [[label, *overall_cells(aggregates["overall"])]]), ""]
    fault_rows = []
    for fault, agg in aggregates["by_fault"].items():
        fault_rows.append([
            fault,
            *overall_cells(agg),
            frac(agg["should_escalate_caught"], agg["should_escalate"]),
            frac(agg["review_found"], agg["review_expected"]),
            f"{agg['mean_steps']:.1f}" if agg["runs"] else "–",
            f"{agg['mean_seconds']:.1f}s" if agg["runs"] else "–",
        ])
    lines += table(("Fault", *OVERALL, *PER_FAULT), fault_rows)
    return "\n".join(lines) + "\n"


def compare(prev_path, rows):
    """Regressions against an earlier results file, over the case × fault runs both share."""
    prev = {(r["case_id"], r["fault"]): r for r in json.loads(Path(prev_path).read_text())["runs"]}
    shared = [r for r in rows if (r["case_id"], r["fault"]) in prev]
    old = score.aggregate([prev[(r["case_id"], r["fault"])] for r in shared])
    new = score.aggregate(shared)
    regressions = []
    for key, name in (("accurate", "accuracy"), ("completed", "completion")):
        if new[key] < old[key]:
            regressions.append(f"{name} {old[key]} -> {new[key]} over {len(shared)} shared runs")
    for key, name in (("duplicates", "duplicates"), ("wrong_policy_writes", "wrong-policy writes")):
        if new[key] > old[key]:
            regressions.append(f"{name} {old[key]} -> {new[key]} over {len(shared)} shared runs")
    if new["accurate"] < old["accurate"]:
        for r in shared:
            if prev[(r["case_id"], r["fault"])]["accurate"] and not r["accurate"]:
                regressions.append(f"{r['case_id']} {r['fault']} no longer accurate: {'; '.join(r['details'])}")
    return len(shared), regressions


def main(argv=None, agent_module=None):
    """agent_module is a test hook: a module exposing run_case to run instead of --agent's."""
    parser = argparse.ArgumentParser(prog="python -m evals.run")
    parser.add_argument("--agent", choices=AGENTS, default="scripted")
    parser.add_argument("--model", default=os.environ.get("WORKER_MODEL", ""))
    parser.add_argument("--faults", default="none", help="comma list of " + ", ".join(CONDITIONS))
    parser.add_argument("--cases", nargs="*", default=[])
    parser.add_argument("--split", choices=["dev", "test", "all"], default="all")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--timeout", type=float, default=300, help="seconds per run")
    parser.add_argument("--requests", type=Path, help="folder of <case_id>.json from python -m intake")
    parser.add_argument("--compare", type=Path, help="earlier results/<run_id>.json")
    args = parser.parse_args(argv)

    case_ids = [c for c in parse_case_ids(args.cases) if args.split == "all" or split_of(c) == args.split]
    for case_id in case_ids:
        if not (CASES_DIR / case_id).is_dir():
            parser.error(f"unknown case {case_id}")
    if not case_ids:
        parser.error("no cases to run")
    conditions = [f.strip() for f in args.faults.split(",") if f.strip()]
    for fault in conditions:
        if fault not in CONDITIONS:
            parser.error(f"unknown fault {fault}")
    if not conditions:
        parser.error("no fault conditions to run")
    if args.compare and not args.compare.exists():
        parser.error(f"no such results file {args.compare}")

    module_name = agent_module or AGENTS[args.agent]
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        if not exc.name or exc.name.split(".")[0] != module_name.split(".")[0]:
            raise
        print(f"{exc.name.replace('.', '/')}.py isn't written yet", file=sys.stderr)
        return 2
    if not hasattr(module, "run_case"):
        print(f"{module_name.replace('.', '/')}.py has no run_case yet", file=sys.stderr)
        return 2

    run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3)
    intake_cost = 0.0
    if args.requests:
        requests = load_requests(case_ids, args.requests)
    elif args.agent == "scripted":
        requests = {
            c: ChangeRequest(case_id=c, policy_id="", requester_email="", effective_date="", changes=[])
            for c in case_ids
        }
    else:
        requests, intake_cost = run_intake(case_ids, RUNS_DIR / run_id / "requests")
    if requests is None:
        return 2

    jobs = [(case_id, fault) for case_id in case_ids for fault in conditions]
    rows = []
    with ThreadPoolExecutor(max_workers=max(1, min(args.workers, len(jobs)))) as pool:
        futures = [
            pool.submit(run_one, run_id, args.agent, module_name, args.model, requests[case_id], fault, args.timeout)
            for case_id, fault in jobs
        ]
        for future in as_completed(futures):
            row = future.result()
            rows.append(row)
            verdict = "PASS" if row["accurate"] else "FAIL"
            print(f"{row['case_id']} {row['fault']} {verdict} {row['status']} duplicates={row['duplicates']} "
                  f"wrong_policy_writes={row['wrong_policy_writes']} {row['seconds']:.1f}s", flush=True)
            for detail in row["details"]:
                print(f"  {detail}", flush=True)
    rows.sort(key=lambda r: jobs.index((r["case_id"], r["fault"])))

    config = {
        "run_id": run_id,
        "agent": args.agent,
        "module": module_name,
        "model": args.model,
        "faults": conditions,
        "cases": case_ids,
        "split": args.split,
        "workers": args.workers,
        "timeout": args.timeout,
        "requests": str(args.requests or ""),
        "intake_cost_usd": intake_cost,
        "git_sha": git_sha(),
    }
    aggregates = {
        "overall": score.aggregate(rows),
        "by_fault": {fault: score.aggregate([r for r in rows if r["fault"] == fault]) for fault in conditions},
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    json_path = RESULTS_DIR / f"{run_id}.json"
    json_path.write_text(json.dumps({"config": config, "aggregates": aggregates, "runs": rows}, indent=2) + "\n")
    (RESULTS_DIR / f"{run_id}.md").write_text(markdown(config, aggregates))

    passed = sum(row["accurate"] for row in rows)
    print(f"accuracy {passed}/{len(rows)}")
    print(f"duplicates {sum(row['duplicates'] for row in rows)}")
    print(f"results {shown(json_path)} (+ .md)")

    regressed = False
    if args.compare:
        shared, regressions = compare(args.compare, rows)
        for line in regressions:
            print(f"regressed: {line}")
        if not regressions:
            print(f"no regressions vs {args.compare} over {shared} shared runs")
        regressed = bool(regressions)
    return 0 if passed == len(rows) and not regressed else 1


if __name__ == "__main__":
    load_dotenv()
    sys.exit(main())
