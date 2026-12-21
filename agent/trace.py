"""C5 trace events, one JSON line per step. Shared by every agent in a run."""
from datetime import datetime, timezone
from pathlib import Path

from contracts.trace import TraceEvent


class Trace:
    def __init__(self, case_id, path):
        self.case_id = case_id
        self.step = 0
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.file = Path(path).open("w")

    def log(self, kind, summary, output="", ok=True, model="", tokens=0, cost=0.0, rules=()):
        self.step += 1
        event = TraceEvent(case_id=self.case_id, step=self.step, ts=datetime.now(timezone.utc).isoformat(), kind=kind,
                           model=model, input_summary=summary[:300], output=str(output)[:2000], tokens=tokens,
                           cost_usd=round(cost, 6), ok=ok, rules=list(rules))
        self.file.write(event.model_dump_json() + "\n")
        self.file.flush()

    def close(self):
        self.file.close()
