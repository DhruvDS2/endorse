# data/

- `seed/` — synthetic policies (no real people).
- `cases/{case_id}/` — `email.txt`, `attachments/`, `meta.json` (from `templates/case/`).
- `truth/{case_id}.json` — expected end state. Read only by `evals/score.py`.
