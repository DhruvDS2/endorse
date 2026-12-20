"""C5 · Trace event, written as JSONL (one line per event). Frozen."""
from typing import Literal

from pydantic import BaseModel


class TraceEvent(BaseModel):
    case_id: str
    step: int
    ts: str
    kind: Literal["observe", "decide", "act", "verify", "recover", "escalate", "done"]
    model: str = ""
    input_summary: str = ""
    output: str = ""
    tokens: int = 0
    cost_usd: float = 0.0
    ok: bool = True
    rules: list[str] = []   # servicing-manual section ids cited by a decide event, e.g. ["§4.3", "§9.2"]
