# data/

- `seed/` — synthetic policies (no real people).
- `cases/{case_id}/` — `email.txt`, `attachments/`, `meta.json` (from `templates/case/`).
- `cases/hard_*/` — the hard set; meta.json adds `category` (ambiguity, conflict, messy, rules, out_of_scope, safety, panel).
- `truth/{case_id}.json` — expected end state. Read only by `evals/score.py`.
