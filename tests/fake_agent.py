"""Fake agents for tests/test_run.py, passed to evals.run.main(agent_module=...). FAKE_AGENT picks one."""
import json
import os
import subprocess
import time
from pathlib import Path

from contracts.agent import Outcome
from contracts.trace import TraceEvent
from evals import scripted_agent


def run_case(request, panel, model, trace_path, ask_human):
    mode = os.environ["FAKE_AGENT"]
    if mode == "twice":
        scripted_agent.run_case(request, panel, model, trace_path, ask_human)
        return scripted_agent.run_case(request, panel, model, trace_path, ask_human)
    if mode == "ask":
        answers = ask_human(["changes.0.license_no", "changes.0.first"])
        return Outcome(status="done", reason=json.dumps(answers))
    if mode == "sleep":
        child = subprocess.Popen(["sleep", "60"])
        Path(trace_path).with_suffix(".pid").write_text(str(child.pid))
        time.sleep(60)
    if mode == "costly":
        event = TraceEvent(case_id=request.case_id, step=1, ts="2026-12-14T10:00:00+00:00", kind="decide",
                           cost_usd=1.0)
        Path(trace_path).write_text(event.model_dump_json() + "\n")
    return Outcome(status="done")
