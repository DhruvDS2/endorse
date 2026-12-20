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

- **C1 · PolicyDesk DB** — `contracts/schema.sql`. Tables: policies (with 6-month `term_start`/`term_end` and a mailing address), drivers (with `suffix`), vehicles, endorsements (`status` bound | pending_uw, `prorated_delta_cents`, `is_rating`), audit_log. The scorer counts duplicate writes from `audit_log`.
- **C2 · PolicyDesk UI** (what the agent sees)
  - `/login` (user/pass from `.env`; session dies after N idle minutes)
  - `/policies?q=` → results table
  - `/policy/{id}` with tabs Summary | Drivers | Vehicles | Address | History
  - Wave 3: a change is a job — Start Policy Change (effective date) → edit tabs → Quote (prorated premium delta) → Bind & Issue → "Policy Change (Bound)" or "Policy Change (Pending UW Decision)". Effective date ≤ 30 days ahead; backdating needs an approval code; replacing a vehicle needs a bill-of-sale upload; an out-of-sequence date opens a conflict screen. Non-rating changes (mailing address, name correction) don't re-rate. Every write goes to `audit_log`.
  - "Today" for date rules is env `PANEL_TODAY` (ISO date), default the real date; the eval runner sets it per case.
  - Element ids are ugly and unstable on purpose; visible labels are stable.
- **C3 · Faults** — `slow` (2–8s), `popup` (modal over the form), `timeout` (session dies mid-form), `false_fail` (Bind shows an error but the write committed), `false_success` (Bind shows success but nothing was written; hook `bind_is_fake`), `stale` (search lags one load behind a write). Set per case in `meta.json` or from Fault lab. Hook signatures are frozen in `panel/faults.py`; `panel/app.py` calls them.
- **C4 · ChangeRequest** — `contracts/change_request.py` (pydantic). Change types: address, add_driver (with suffix), remove_driver, replace_vehicle, mailing_address, name_correction. Also carries `approval_code` (for backdated changes) and `documents` (type → attachment path, e.g. the bill of sale the agent uploads), both filled by intake.
- **C5 · Trace event** — `contracts/trace.py`, JSONL, one line per event. Decide events may cite servicing-manual sections in `rules` (e.g. `["§9.2"]`); `agent/planner.py` gets them from `rules.retrieve()`.
- **C7 · Agent entrypoint** — `contracts/agent.py`. Every agent module exposes `run_case(request, panel, model, trace_path, ask_human) -> Outcome`; `evals/run.py` calls it. `ask_human` answers field-review pauses.
- **C6 · Case folder** — `data/cases/{case_id}/email.txt`, `attachments/*`, `meta.json`. Truth lives in `data/truth/{case_id}.json` (shape: `templates/case/truth.json`; `expected_changes` is a list of C4 `Change` objects; `expected_outcome` is verified | review_field | escalate_rule | pending_uw | no_change) and is read **only** by `evals/score.py`.
- **C8 · Write intent** — `contracts/write_intent.py`. The model proposes a `WriteIntent` (change, expected fields, fields to ignore); code builds `idem_key = case_id:step:change.type`, commits, reads back in a fresh session and returns a `WriteResult` (verified | mismatch | unconfirmed + diff). Used by `agent/verify.py`.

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
