# Architecture

**Stack:** Python 3.12 (uv) · FastAPI · SQLite · Jinja · Playwright · Anthropic SDK · `web/` is Vite + React + TypeScript (Bun)

## Components

| # | Component | Path | Owner |
|---|---|---|---|
| 1 | PolicyDesk 2004: legacy admin panel + rating | `panel/` | lane L1 |
| 2 | Fault lab: fault injector | `panel/faults.py` | lane L2 |
| 3 | Seed data, 40 cases, hidden truth | `data/` | lane L3 |
| 4 | Intake: email + docs → ChangeRequest | `intake/` | lane L4 |
| 5 | Model client (Anthropic now, model-agnostic interface) | `agent/models.py` | **Dhruv** |
| 6 | SOP planner | `agent/planner.py` | **Dhruv** |
| 7 | Agent loop | `agent/loop.py` | **Dhruv** |
| 8 | Verifier + recovery | `agent/verify.py`, `agent/recover.py` | **Dhruv** |
| 9 | Endorse API (cases, traces, review actions, evals) | `api/` | lane L6 |
| 10 | Dashboard | `web/` | lane L6 |
| 11 | Eval runner + scorer | `evals/` | lane L5 |

## Contracts (frozen, in `contracts/`)
Lanes code against these. A change goes through the orchestrator, once, for everyone.

- **C1 · PolicyDesk DB** — `contracts/schema.sql`. Tables: policies, drivers, vehicles, endorsements, audit_log. The scorer counts duplicate writes from `audit_log`.
- **C2 · PolicyDesk UI** (what the agent sees)
  - `/login` (user/pass from `.env`; session dies after N idle minutes)
  - `/policies?q=` → results table
  - `/policy/{id}` with tabs Summary | Drivers | Vehicles | Address | History
  - Edits are multi-step: Start Endorsement → edit → Review → Save. Save re-rates and writes `audit_log`.
  - Element ids are ugly and unstable on purpose; visible labels are stable.
- **C3 · Faults** — `slow` (2–8s), `popup` (modal over the form), `timeout` (session dies mid-form), `false_fail` (Save shows an error but the write committed), `stale` (search lags one load behind a write). Set per case in `meta.json` or from Fault lab. Hook signatures are frozen in `panel/faults.py`; `panel/app.py` calls them.
- **C4 · ChangeRequest** — `contracts/change_request.py` (pydantic).
- **C5 · Trace event** — `contracts/trace.py`, JSONL, one line per event.
- **C7 · Agent entrypoint** — `contracts/agent.py`. Every agent module exposes `run_case(request, panel, model, trace_path, ask_human) -> Outcome`; `evals/run.py` calls it. `ask_human` answers field-review pauses.
- **C6 · Case folder** — `data/cases/{case_id}/email.txt`, `attachments/*`, `meta.json`. Truth lives in `data/truth/{case_id}.json` (shape: `templates/case/truth.json`; `expected_changes` is a list of C4 `Change` objects) and is read **only** by `evals/score.py`.

## Data flow
1. Intake → ChangeRequest. Any required field < 0.85 or in `missing` → review queue.
2. Planner: SOP + ChangeRequest → ordered steps + expected end state.
3. Loop, per step: observe (accessibility tree) → model picks one tool (`click`, `type`, `select`, `read_record`, `done`, `escalate`) → Playwright acts → trace event.
4. Verifier, per write: pre-check (already applied? skip) → act → open a **fresh session** and read the record back through the UI → diff against expected.
5. Recovery: timeout or popup → re-login, re-read, resume from the last verified step. Never redo a write without re-reading first.
6. Done or escalate → trace closed.

## Hard rules
- The verifier and the scorer are plain code. Models propose actions; code checks outcomes.
- Per-policy lock: two runs never touch the same policy at once.
- Nothing in `agent/` or `intake/` may read `data/truth/` or the panel DB directly.
