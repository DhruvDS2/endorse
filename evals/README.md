# evals/

- `run.py` — resets the DB, runs cases with an agent (`scripted`, `baseline`, `endorse`) × model × faults × k, collects traces. `--max-spend` caps the whole run's cost.
- `score.py` — the only code allowed to read `data/truth/` and the panel DB. Metrics per EVALS.md.
- `graders.py` — the 8 pure-code graders behind pass@1 and pass^k.
- `gen_from_sop.py` — SOP front matter → `sop_*` cases (`make sop-tests`).
- `scripted_agent.py` — fixed Playwright script, a pipeline sanity check. The real agent is `--agent endorse` (`agent/loop.py`).
