# evals/

- `run.py` — resets the DB, runs cases with an agent (`scripted`, `baseline`, `endorse`) × model × faults, collects traces.
- `score.py` — the only code allowed to read `data/truth/` and the panel DB. Metrics per EVALS.md.
- `scripted_agent.py` — Wave 0 stand-in agent until Dhruv's loop exists.
