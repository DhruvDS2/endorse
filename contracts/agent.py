"""C7 · Agent entrypoint: what evals/run.py calls for every agent (scripted, baseline, endorse). Frozen.

Each agent module (evals/scripted_agent.py, agent/baseline.py, agent/loop.py) exposes a `run_case` function
matching `RunCase`. It works only through the browser against panel.base_url, writes C5 TraceEvent lines
to trace_path, and never reads data/truth/, meta.json or the panel DB.
"""
from pathlib import Path
from typing import Callable, Literal

from pydantic import BaseModel

from contracts.change_request import ChangeRequest


class Panel(BaseModel):
    base_url: str
    user: str
    password: str


class Outcome(BaseModel):
    status: Literal["done", "escalated", "error"]
    reason: str = ""
    review_fields: list[str] = []   # C4 paths the agent paused on and sent to ask_human


# Blocks until a human fills the given C4 paths ("changes.1.dob"); returns {path: value}.
AskHuman = Callable[[list[str]], dict[str, str | int | bool]]

RunCase = Callable[[ChangeRequest, Panel, str, Path, AskHuman], Outcome]
