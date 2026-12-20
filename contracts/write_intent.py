"""C8 · Write intent and write result. Frozen.

The model proposes a WriteIntent; deterministic code commits it, reads the record back in a fresh
session, diffs it against `expected` and returns a WriteResult. The idempotency key is built here from
the case id, step and change type, never taken from model output.
"""
from typing import Literal

from pydantic import BaseModel, model_validator

from contracts.change_request import Change


class WriteIntent(BaseModel):
    case_id: str
    step: int
    policy_id: str
    change: Change
    expected: dict          # field -> value the record must hold after the write
    ignore: list[str] = []  # fields the diff skips, e.g. created_at
    idem_key: str = ""

    @model_validator(mode="after")
    def build_idem_key(self):
        key = f"{self.case_id}:{self.step}:{self.change.type}"
        if self.idem_key and self.idem_key != key:
            raise ValueError(f"idem_key must be {key!r}, built in code")
        self.idem_key = key
        return self


class WriteResult(BaseModel):
    status: Literal["verified", "mismatch", "unconfirmed"]
    diff: dict = {}         # field -> {"want": ..., "got": ...}; empty when verified
