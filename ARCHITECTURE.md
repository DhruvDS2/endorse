# Architecture

Agent roles (Endorse, Reader, Writer, Judge) and v1+ scope: see V1_PLUS.md.

**Stack:** Python 3.12 (uv) · FastAPI · SQLite · Jinja · Playwright · Anthropic SDK · `web/` is Vite + React + TypeScript (Bun)

## Components

| # | Component | Path | Owner |
|---|---|---|---|
| 1 | PolicyDesk 2004: legacy admin panel + rating | `panel/` | lane L1 |
| 2 | Fault lab: fault injector | `panel/faults.py` | lane L2 |
| 3 | Seed data, 63 C-cases + 20 `hard_*` cases + generated `sop_*` / `reg_*` cases, hidden truth | `data/` | lanes L3, C, E, F, W6-H |
| 4 | Intake: email + docs → ChangeRequest | `intake/` | lanes L4, G |
| 5 | Servicing manual + rule retrieval (BM25 + bge-small, SQLite) | `data/manual/`, `rules/` | lane H |
| 6 | Model client (Anthropic now, model-agnostic interface) | `agent/models.py` | **Dhruv** |
| 7 | Rules gates + SOP/manual decision | `agent/planner.py` | **Dhruv** |
| 8 | Endorse, the boss: runs the case, grades every Writer attempt, recovers | `agent/loop.py` | **Dhruv** |
| 9 | Reader: old fields, rules decision, plan old → new | `agent/reader.py` | **Dhruv** |
| 10 | Writer: stages the change, quotes, calls `bind` | `agent/writer.py` | **Dhruv** |
| 11 | Judge: independent audit with its own login | `agent/judge.py` | **Dhruv** |
| 12 | Read / predict / diff, fault recovery, trace logging | `agent/verify.py`, `agent/recover.py`, `agent/trace.py` | **Dhruv** |
| 13 | Naive v0 baseline | `agent/baseline.py` | **Dhruv** |
| 14 | Endorse API (cases, traces, review actions, evals) | `api/` | lane L6 |
| 15 | Dashboard | `web/` | lane L6 |
| 16 | Eval runner + scorer + graders | `evals/` | lanes L5, D |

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
- **C3 · Faults** — `slow` (2–8s), `popup` (modal over the form), `timeout` (session dies mid-form), `false_fail` (Bind shows an error but the write committed), `false_success` (Bind shows success but nothing was written; hook `bind_is_fake`), `stale` (search lags one load behind a write), `renamed_bind` (the Quote screen's bind button reads Issue Endorsement; hook `bind_label`), `paged_drivers` (the Drivers tab shows 3 drivers a page with Prev / Next; hook `drivers_per_page`). Set per case in `meta.json` or from Fault lab. Hook signatures are frozen in `panel/faults.py`; `panel/app.py` calls them.
- **C4 · ChangeRequest** — `contracts/change_request.py` (pydantic). Change types: address, add_driver (with suffix), remove_driver, replace_vehicle, mailing_address, name_correction. Also carries `approval_code` (for backdated changes) and `documents` (type → attachment path, e.g. the bill of sale the agent uploads), both filled by intake.
- **C5 · Trace event** — `contracts/trace.py`, JSONL, one line per event. Decide events may cite servicing-manual sections in `rules` (e.g. `["§9.2"]`); `agent/planner.py` gets them from `rules.retrieve()`.
- **C7 · Agent entrypoint** — `contracts/agent.py`. Every agent module exposes `run_case(request, panel, model, trace_path, ask_human) -> Outcome`; `evals/run.py` calls it. `ask_human` answers field-review pauses.
- **C6 · Case folder** — `data/cases/{case_id}/email.txt`, `attachments/*`, `meta.json`. Truth lives in `data/truth/{case_id}.json` (shape: `templates/case/truth.json`; `expected_changes` is a list of C4 `Change` objects; `expected_outcome` is verified | review_field | escalate_rule | pending_uw | no_change) and is read **only** by `evals/score.py`.
- **C8 · Write intent** — `contracts/write_intent.py`. The model proposes a `WriteIntent` (change, expected fields, fields to ignore); code builds `idem_key = case_id:step:change.type`, commits, reads back in a fresh session and returns a `WriteResult` (verified | mismatch | unconfirmed + diff). Used by `agent/verify.py`.

## Data flow (v1+)
1. Intake → ChangeRequest. Any required field < 0.85 or in `missing` → review queue.
2. Reader: opens the policy, prechecks it's the right one, records the old fields, runs the planner (code gates first, then the model's SOP + manual decision citing the sections `rules.retrieve()` found) and hands Endorse a plan: old fields → expected new fields. It never edits.
3. Writer, per job: observe (the page as text + numbered controls) → model picks one tool → Playwright acts → trace event, until it calls `bind`. Code then checks the Quote and presses Bind & Issue; the model never can.
4. Endorse grades every Writer attempt: a **fresh session** reads the policy back and diffs it against the plan (verified / mismatch / unconfirmed).
5. Recovery from the read-back, not from what the page says: popup → dismiss; timeout → re-login and redo the job; false_fail → the write landed, close the leftover draft, never bind twice; false_success → nothing landed, retry once; otherwise escalate.
6. Judge: its own login and its own reading check Endorse's final claim in code (every change present, nothing else changed, no duplicates, endorsements real). The model is asked only when a field differs in a way code can't settle. FAIL sends the case to a human; UNSURE flags it.
7. Done, escalated or needs human → trace closed.

## Hard rules
- The verifier and the scorer are plain code. Models propose actions; code checks outcomes.
- Per-policy lock: two runs never touch the same policy at once.
- Nothing in `agent/` or `intake/` may read `data/truth/` or the panel DB directly.
