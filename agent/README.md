# agent/ — Dhruv's hand-written core (protected)

No subagent edits these files.

| File | Job |
|---|---|
| `models.py` | `complete(messages, tools)` → tool calls. Anthropic adapter; interface stays model-agnostic. |
| `loop.py` | observe (accessibility tree) → model picks one tool → Playwright acts → trace event |
| `baseline.py` | frozen copy of loop v0 (no pre-check, no read-back, no recovery) |
| `verify.py` | snapshot · pre-check · fresh-session read-back · diff vs expected |
| `recover.py` | popup → timeout → false_fail → slow → stale, one at a time |
| `planner.py` | SOP + ChangeRequest → ordered steps + expected end state |
