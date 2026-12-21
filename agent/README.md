# agent/ — Dhruv's hand-written core (protected)

No subagent edits these files. Roles and the v1+ plan: `V1_PLUS.md`.

| File | Job |
|---|---|
| `loop.py` | Endorse, the boss: runs the case, grades the Writer, recovers |
| `reader.py` | Reader: old fields, rules decision, plan (old -> new) |
| `writer.py` | Writer: makes the change in PolicyDesk |
| `judge.py` | Judge: independent audit of Endorse's answer |
| `planner.py` | rules, SOP decision, goals |
| `verify.py` | read policy, predict, diff |
| `recover.py` | fault handling |
| `models.py` | Claude adapter |
| `trace.py` | trace logging |
| `baseline.py` | naive v0 to compare against |
