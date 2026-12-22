"""Evals, SOPs and Fault lab: eval summaries from results/, eval jobs, SOP editing, live fault toggles.
Reads results/, traces/, sops/ and data/cases/, never data/truth/ or the panel DB. Saving an SOP runs
evals.gen_from_sop, which writes that SOP's generated cases and their truth."""
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

import yaml
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from api import app as core
from evals import gen_from_sop as gen
from panel import faults as panel_faults

router = APIRouter()

REPO = Path(__file__).resolve().parent.parent
SOPS_DIR = gen.SOPS_DIR
JOBS_DIR = REPO / "data" / "runs" / "jobs"
RUN_CMD = [sys.executable, "-m", "evals.run"]

AGENTS = ("scripted", "baseline", "endorse")
PAID = ("baseline", "endorse")
MATRIX = ("none", "slow", "popup", "timeout", "false_fail", "false_success")
CONDITIONS = (*MATRIX, "stale")
SETS = ("all", "original", "regression", "sop")
SPLITS = ("dev", "test", "all")
NAME = re.compile(r"[A-Za-z0-9._-]+")
FULL = ("all", "original")
BAD_SOP = (ValueError, TypeError, yaml.YAMLError)

# Results table rows: (key, agent, model family or "", sets the run must cover).
ROWS = (
    ("baseline", "baseline", "", FULL),
    ("sonnet", "endorse", "sonnet", ("all",)),
    ("haiku", "endorse", "haiku", FULL),
    ("opus", "endorse", "opus", FULL),
    ("regression", "endorse", "", ("regression",)),
)

JOBS = {}
JOBS_LOCK = threading.Lock()


# ---------- eval results ----------

def results():
    """(mtime, results data) for every results file with a config, newest first."""
    found = []
    for path in core.RESULTS_DIR.glob("*.json") if core.RESULTS_DIR.is_dir() else []:
        data = core.read_json(path)
        if data and isinstance(data.get("config"), dict) and data["config"].get("run_id"):
            found.append((path.stat().st_mtime, data))
    return sorted(found, key=lambda item: (item[0], item[1]["config"]["run_id"]), reverse=True)


def models_of(cfg):
    return cfg.get("models") or [m for m in str(cfg.get("model", "")).split(",") if m] or [""]


def family(model):
    match = re.fullmatch(r"claude-([a-z]+)-.*", model or "")
    return match[1] if match else ""


def scope(data, model=None):
    """(overall, by_fault) aggregates for one model of a run, or for the whole run."""
    agg = data.get("aggregates") or {}
    mine = (agg.get("by_model") or {}).get(model) if model is not None else None
    if mine:
        return mine.get("overall") or {}, mine.get("by_fault") or {}
    return agg.get("overall") or {}, agg.get("by_fault") or {}


def metrics(agg):
    keys = ("runs", "passed", "pass_k_passed", "pass_k_groups", "duplicates", "unintended_changes",
            "correct_outcome", "cost_usd", "verified_changes", "cost_per_verified_change")
    return {**{key: agg.get(key) for key in keys}, "by_outcome": agg.get("by_outcome") or {}}


def run_info(mtime, data):
    cfg = data["config"]
    overall, _ = scope(data)
    return {
        "id": cfg["run_id"],
        "agent": cfg.get("agent", ""),
        "models": [m for m in models_of(cfg) if m],
        "set": cfg.get("set", ""),
        "split": cfg.get("split", ""),
        "k": cfg.get("k"),
        "cases": len(cfg.get("cases") or []),
        "faults": cfg.get("faults") or [],
        "created": datetime.fromtimestamp(mtime, timezone.utc).isoformat(),
        "passed": overall.get("passed"),
        "total": overall.get("runs"),
    }


def grader_rates(rows):
    """One entry per grader the run's rows carry, in first-seen order."""
    names = list(dict.fromkeys(name for row in rows for name in row.get("graders") or {}))
    return [
        {
            "name": name,
            "passes": sum((row.get("graders") or {}).get(name) is True for row in rows),
            "runs": sum(name in (row.get("graders") or {}) for row in rows),
        }
        for name in names
    ]


def fault_rates(by_fault):
    return {
        fault: {"passed": by_fault[fault].get("passed"), "runs": by_fault[fault].get("runs")}
        for fault in MATRIX if fault in by_fault
    }


def table_row(found, key, agent, fam, sets):
    """The newest run of `agent` (model family `fam`) over one of `sets`, or no run."""
    for _, data in found:
        cfg = data["config"]
        if cfg.get("agent") != agent or cfg.get("set") not in sets:
            continue
        for model in models_of(cfg):
            if not fam or family(model) == fam:
                overall, by_fault = scope(data, model)
                return {"key": key, "run_id": cfg["run_id"], "model": model, "k": cfg.get("k"),
                        **metrics(overall), "by_fault": fault_rates(by_fault)}
    return {"key": key, "run_id": None}


def default_run(found):
    """Newest Endorse run over a case set, else newest run over a set, else newest run."""
    for want in (lambda c: c.get("agent") == "endorse" and c.get("set") != "listed",
                 lambda c: c.get("set") != "listed",
                 lambda c: True):
        for item in found:
            if want(item[1]["config"]):
                return item
    return None


def saved_fixes():
    return sum(1 for p in core.CASES_DIR.glob("reg_*") if p.is_dir()) if core.CASES_DIR.is_dir() else 0


@router.get("/api/evals")
def evals_summary(run: str | None = None):
    found = results()
    if run:
        picked = next((item for item in found if item[1]["config"]["run_id"] == run), None)
        if not picked:
            raise HTTPException(404, "no such run")
    else:
        picked = default_run(found)
    selected = None
    if picked:
        overall, by_fault = scope(picked[1])
        selected = {
            **run_info(*picked),
            **metrics(overall),
            "graders": grader_rates(picked[1].get("runs") or []),
            "by_fault": fault_rates(by_fault),
        }
    return {
        "runs": [run_info(*item) for item in found],
        "run": selected,
        "rows": [table_row(found, *spec) for spec in ROWS],
        "faults": list(MATRIX),
        "regression_saved": saved_fixes(),
    }


# ---------- eval jobs ----------

class RunBody(BaseModel):
    agent: str = "scripted"
    models: list[str] = []
    set: str | None = None
    cases: list[str] = []
    k: int = 3
    faults: list[str] = ["none"]
    split: str = "all"
    confirm_paid: bool = False


def eval_command(body):
    problems = []
    if body.agent not in AGENTS:
        problems.append(f"unknown agent {body.agent!r}")
    if body.set is not None and body.set not in SETS:
        problems.append(f"unknown set {body.set!r}")
    if body.split not in SPLITS:
        problems.append(f"unknown split {body.split!r}")
    if not 1 <= body.k <= 10:
        problems.append("k must be 1 to 10")
    if not body.faults or set(body.faults) - set(CONDITIONS):
        problems.append(f"faults must be some of {', '.join(CONDITIONS)}")
    if any(not NAME.fullmatch(m) for m in body.models):
        problems.append("bad model name")
    if body.cases and body.set:
        problems.append("give cases or set, not both")
    missing = [c for c in body.cases if not NAME.fullmatch(c) or not (core.CASES_DIR / c).is_dir()]
    if missing:
        problems.append(f"unknown case {', '.join(missing)}")
    if problems:
        raise HTTPException(422, "; ".join(problems))
    if body.agent in PAID and not body.confirm_paid:
        raise HTTPException(400, f"the {body.agent} agent calls the Claude API; send confirm_paid: true to start it")
    cmd = [*RUN_CMD, "--agent", body.agent, "--k", str(body.k), "--split", body.split,
           "--faults", ",".join(dict.fromkeys(body.faults))]
    if body.models:
        cmd += ["--models", ",".join(dict.fromkeys(body.models))]
    if body.cases:
        cmd += ["--cases", *body.cases]
    elif body.set:
        cmd += ["--set", body.set]
    return cmd


def job_view(job_id, job):
    code = job["proc"].poll()
    try:
        text = job["log"].read_text(errors="replace")
    except OSError:
        text = ""
    lines = [line for line in text.splitlines() if line.strip()]
    made = re.search(r"^results (?:\S*/)?([\w-]+)\.json", text, re.M)
    status = "running" if code is None else "finished" if made else "failed"
    return {
        "id": job_id,
        "status": status,
        "exit_code": code,
        "run_id": made[1] if made else None,
        "message": lines[-1] if lines else "",
        "tail": lines[-40:],
        "args": job["args"],
        "started": job["started"],
    }


@router.post("/api/evals/run")
def start_eval(body: RunBody):
    cmd = eval_command(body)
    with JOBS_LOCK:
        busy = [job_id for job_id, job in JOBS.items() if job["proc"].poll() is None]
        if busy:
            raise HTTPException(409, f"eval job {busy[0]} is still running")
        JOBS_DIR.mkdir(parents=True, exist_ok=True)
        job_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3)
        log = JOBS_DIR / f"{job_id}.log"
        with open(log, "wb") as out:
            proc = subprocess.Popen(
                cmd, cwd=REPO, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                env={**os.environ, "PYTHONUNBUFFERED": "1"}, start_new_session=True,
            )
        JOBS[job_id] = {"proc": proc, "log": log, "args": cmd[len(RUN_CMD):],
                        "started": datetime.now(timezone.utc).isoformat()}
        return job_view(job_id, JOBS[job_id])


@router.get("/api/evals/jobs")
def list_jobs():
    with JOBS_LOCK:
        return [job_view(job_id, job) for job_id, job in sorted(JOBS.items(), reverse=True)]


@router.get("/api/evals/jobs/{job_id}")
def job_status(job_id: str):
    with JOBS_LOCK:
        if job_id not in JOBS:
            raise HTTPException(404, "no such job")
        return job_view(job_id, JOBS[job_id])


# ---------- SOPs ----------

def sop_path(name):
    if not NAME.fullmatch(name) or name not in gen.sop_names(SOPS_DIR):
        raise HTTPException(404, "no such SOP")
    return SOPS_DIR / f"{name}.md"


def sop_title(name, text):
    try:
        _, prose = gen.split_front_matter(text)
    except BAD_SOP:
        prose = text
    heading = next((line[2:].strip() for line in prose.splitlines() if line.startswith("# ")), "")
    return re.sub(r"^SOP\s*·\s*", "", heading) or name.replace("_", " ").capitalize()


def read_rules(name, sops_dir):
    """(rules, "") or (None, why the front matter won't do)."""
    try:
        return gen.rules(name, sops_dir=sops_dir), ""
    except yaml.YAMLError as exc:
        return None, f"front matter is not valid YAML: {exc}"
    except (ValueError, TypeError) as exc:
        return None, str(exc)


def check_sop(name, text):
    if not text.startswith("---\n"):
        return None, "the file must start with --- front matter"
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / f"{name}.md").write_text(text)
        found, error = read_rules(name, tmp)
    if error:
        return None, error
    if not found:
        return None, "front matter lists no rules"
    if not gen.split_front_matter(text)[1].strip():
        return None, "the SOP needs prose below the front matter"
    return found, ""


def sop_results():
    """(run id, case id -> {passed, runs}) from the newest results run over the sop set."""
    for _, data in results():
        cfg = data["config"]
        cases = cfg.get("cases") or []
        if cfg.get("set") == "sop" or (cases and all(c.startswith("sop_") for c in cases)):
            out = {}
            for row in data.get("runs") or []:
                seen = out.setdefault(row["case_id"], {"passed": True, "runs": 0})
                seen["runs"] += 1
                seen["passed"] = seen["passed"] and bool(row.get("passed", row.get("accurate")))
            return cfg["run_id"], out
    return None, {}


def example_line(case_id):
    """The first line of the generated email that says what the customer wants."""
    try:
        text = (core.CASES_DIR / case_id / "email.txt").read_text()
    except OSError:
        return ""
    for line in text.partition("\n\n")[2].splitlines():
        line = line.strip().removeprefix("- ")
        if line and not re.fullmatch(r"(hi|hello|dear)\b.*,", line, re.I) and not line.endswith(":"):
            return line
    return ""


def sop_tests(name, found, last):
    happy = {"id": gen.HAPPY, "when": "every field present and no rule applies", "outcome": "verified"}
    tests = []
    for rule in [happy, *found]:
        case_id = gen.case_id(name, rule["id"])
        exists = (core.CASES_DIR / case_id).is_dir()
        tests.append({
            "case_id": case_id if exists else None,
            "rule": rule["id"],
            "when": rule["when"],
            "outcome": rule["outcome"],
            "example": example_line(case_id) if exists else "",
            "last_run": last.get(case_id) if exists else None,
        })
    return tests


def sop_view(name, last):
    text = (SOPS_DIR / f"{name}.md").read_text()
    found, error = read_rules(name, SOPS_DIR)
    tests = sop_tests(name, found or [], last)
    built = [t for t in tests if t["case_id"]]
    ran = [t for t in built if t["last_run"]]
    return {
        "name": name,
        "title": sop_title(name, text),
        "path": f"sops/{name}.md",
        "rules": len(found) if found is not None else None,
        "tests": len(built),
        "ran": len(ran),
        "passed": sum(t["last_run"]["passed"] for t in ran),
        "error": error,
        "text": text,
        "test_rows": tests,
    }


@router.get("/api/sops")
def list_sops():
    run_id, last = sop_results()
    views = [sop_view(name, last) for name in gen.sop_names(SOPS_DIR)]
    return {"run_id": run_id, "sops": [{k: v for k, v in view.items() if k not in ("text", "test_rows")}
                                       for view in views]}


@router.get("/api/sops/{name}")
def get_sop(name: str):
    sop_path(name)
    run_id, last = sop_results()
    return {**sop_view(name, last), "run_id": run_id}


class SopText(BaseModel):
    text: str


@router.put("/api/sops/{name}")
def save_sop(name: str, body: SopText):
    path = sop_path(name)
    found, error = check_sop(name, body.text)
    if error:
        raise HTTPException(422, error)
    before = path.read_text()
    path.write_text(body.text)
    try:
        case_ids = gen.generate(sops=[name], sops_dir=SOPS_DIR, data_dir=core.CASES_DIR.parent)
    except Exception as exc:
        path.write_text(before)
        raise HTTPException(422, f"could not generate tests, SOP not saved: {exc}") from None
    return {"name": name, "rules": len(found), "case_ids": case_ids}


# ---------- Fault lab ----------

def panel_db():
    return os.environ.get("PANEL_DB") or str(REPO / "data" / "panel.db")


def live_cases():
    if not core.CASES_DIR.is_dir():
        return []
    out = []
    for path in sorted(core.CASES_DIR.glob("C-*")):
        if path.is_dir() and core.is_real_case(path.name):
            sop = (core.read_json(path / "meta.json") or {}).get("sop", "")
            out.append({"case_id": path.name, "title": sop.replace("_", " ").capitalize() or "Policy change"})
    return out


def last_case_run():
    """The newest one-case run (what Fault lab starts) and how each of its runs went."""
    for mtime, data in results():
        cfg = data["config"]
        if len(cfg.get("cases") or []) != 1:
            continue
        seen, runs = {}, []
        for row in data.get("runs") or []:
            fault = row.get("fault", "none")
            k = seen[fault] = seen.get(fault, -1) + 1
            runs.append({
                "fault": fault, "k": k, "status": row.get("status", ""),
                "passed": bool(row.get("passed", row.get("accurate"))),
                "duplicates": row.get("duplicates", 0), "seconds": row.get("seconds", 0),
                "recoveries": sum(e["kind"] == "recover" for e in core.read_trace(row)),
            })
        return {**run_info(mtime, data), "case_id": cfg["cases"][0], "rows": runs}
    return None


def faults_view():
    db = panel_db()
    full = Path(db).resolve()
    return {"active": panel_faults.active(db), "available": list(panel_faults.FAULTS),
            "db": str(full.relative_to(REPO)) if full.is_relative_to(REPO) else db,
            "cases": live_cases(), "last_run": last_case_run()}


class FaultBody(BaseModel):
    faults: list[str]
    seed: int = 0


@router.get("/api/faults")
def get_faults():
    return faults_view()


@router.put("/api/faults")
def put_faults(body: FaultBody):
    try:
        panel_faults.set_active(body.faults, seed=body.seed, db_path=panel_db())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    return faults_view()
