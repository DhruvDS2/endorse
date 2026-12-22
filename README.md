# Endorse

An agent that handles insurance policy changes end to end. It reads the customer's email, follows a plain-English SOP, makes the change in a clunky legacy admin panel through the browser, and proves the change is right before closing the case. Unclear inputs and failed checks go to a human review queue.

> Demo GIF: _todo_

## How it works

```
customer email + attachments
   │
   ▼
intake  (LLM extract → ChangeRequest + confidence per field)
   │            └── below 0.85 / missing ──► review queue
   ▼
Reader  (opens the policy, records old fields, code gates + SOP / servicing-manual decision → plan: old → new)
   │            └── rule blocks the case ──► escalate, change nothing
   ▼
Writer  (Playwright + model tools on PolicyDesk 2004, stages the change, calls bind)
   │         ◄── Fault lab: slow, popup, timeout, false_fail, false_success, stale
   ▼
Endorse (boss: code presses Bind & Issue, fresh-session read-back, diff vs plan → done / close draft / retry once / escalate)
   │
   ▼
Judge   (own login, own read-back, code checks; FAIL → human, UNSURE → flag)
   │
   ▼
closed case + trace
```

Roles and the next steps (terminal UI, vision): `V1_PLUS.md`.

## Results

Endorse (Reader / Writer / Judge) on Sonnet 5.5, Dec 21 2026, with patches 01–08 applied. Both agents get the same intake output for every case, so the difference is the agent, not the extraction. Every run is reported, including bad ones.

**Original 40 cases** (C-0001–C-0040, no faults)

| | Endorse | Baseline |
|---|---|---|
| Runs | 120 (40 cases × 3) | 40 (40 cases × 1) |
| Passed | **120/120** | 28/40 |
| pass^3 (all 3 runs of a case pass) | **40/40** | – (1 run each) |
| Unintended changes | **0** | 13, in 4 runs |
| Duplicate writes · wrong-policy writes | 0 · 0 | 0 · 0 |
| Cases that should escalate, escalated | 30/30 | 9/10 |
| Escalations that were right | 30/30 | 9/17 |
| Paused for a human on an unreadable field | 12/12 | 0/4 |
| $ per verified change | **$0.033** | $0.063 |
| Seconds per case | 31.6 | 25.0 |

**Fault lab** (C-0001, C-0002, C-0003, C-0006, C-0007, C-0029: one writing case per change type, × 6 faults, 1 run each)

| | Endorse | Baseline |
|---|---|---|
| Passed | **36/36** | 12/36 |
| Unintended changes | 0 | 3 |
| Duplicate writes | **0** | 9, all under `false_fail` (it re-submits after a fake failure) |
| Runs that finished | 36/36 | 33/36 (3 stuck on the popup) |
| $ per verified change | $0.039 | $0.132 |

By fault, the baseline passed slow 5/6, popup 2/6, timeout 0/6, false_fail 0/6, false_success 1/6, stale 4/6. Endorse passed 6/6 on each.

**Judge lab** (`make judge-lab`, no model calls). The Judge catches 27/27 planted bad outcomes: wrong writes, duplicate or split endorsements, false escalations and false "no change" claims. It raises 3 false alarms in 14 correct outcomes. All 3 are formatting controls that the lab's stand-in model can't settle.

**Limits on these numbers**
- The samples are small. The headline is 40 cases × 3 runs, the baseline 1 run per case, and faults 36 runs. 36/36 means no fault broke Endorse in this sample, not that none can.
- The original 40 are a development set. Endorse first scored 29/40 on them that day, and patches 01–08 fix the failures found there.
  - Those failures came from both halves of the odd/even dev/test split, so the test half isn't held out either.
  - A new hard set, built after the fixes and not tuned on, is the out-of-sample check.
- Only one model was run: Sonnet 5.5. Haiku 5.5 and Opus 5.5 haven't been run.
- These cases haven't been run against the patched agent:
  - the other 23 hand-written cases (the v1 set C-0041–C-0057 and the buried-rule set C-0058–C-0063)
  - the 56 generated SOP cases
  The regression set is still empty.
- Costs are agent spend only. Intake for the 40 cases cost $0.54 once, and both agents share it.

**Every Dec 21 run, in order** (`results/<id>.json`)

| Run | Agent | Cases | Passed | $ |
|---|---|---|---|---|
| 180313-32a505 | Endorse | C-0001, C-0007 | 2/2 | 0.16 |
| 180715-719448 | Endorse, before the fixes | original 40 | 29/40 | 2.37 |
| 181817-7d5db1 | Baseline | original 40 | 10/40, cut off by the account's API usage limit after C-0017 | 1.20 |
| 182511-62a71e | Baseline, re-run | original 40 | 29/40 | 2.39 |
| 202424-47dd63 | Endorse, fixes 01–07 | the 11 failures + 4 cases the fixes could break | 13/15 | 0.44 |
| 212623-00c9df | Endorse, fixes 01–08 | the 2 still failing + 5 the round-2 changes touch | 7/7 | 0.31 |
| 213300-ad15bd | Endorse, k=3 | original 40 | 120/120 | 3.45 |
| 220535-f2bead | Baseline | original 40 | 28/40 | 1.71 |
| 221623-24a627 | Endorse | 6 cases × 6 faults | 36/36 | 1.39 |
| 223433-21dd3f | Baseline | 6 cases × 6 faults | 12/36 | 1.85 |

Earlier, on Dec 20, Endorse v1 (before the Reader / Writer / Judge split) passed C-0001 and C-0007 × 6 faults, 14/14, for $1.13.

Before the fixes, Endorse's failures were:
- a replaced vehicle named with no year
- the rules check running out of tokens
- asking a human for a last name the policy already shows
- no policy number in the email

`patches/README.md` has the details. The baseline mostly breaks by changing fields nobody asked for, by escalating cases it should finish, and by re-submitting after a fake failure.

## Run

```
cp .env.example .env    # add ANTHROPIC_API_KEY
make setup              # python deps, playwright browsers, git hooks
make panel              # PolicyDesk 2004 (legacy panel) on :8001
make api                # Endorse backend on :8002
make web                # dashboard on :5173
make eval               # full eval → results/ (stops at --max-spend, default SPEND_CAP_USD)
make eval ARGS="--agent endorse --cases C-0001,C-0007 --k 1 --workers 1"   # small paid check
make test
```

## Repo map

| Path | What |
|---|---|
| `panel/` | PolicyDesk 2004, the fake legacy admin panel + rating + Fault lab |
| `agent/` | Endorse, Reader, Writer, Judge, planner, verifier, recovery, model client, baseline (hand-written) |
| `intake/` | email + attachments → ChangeRequest |
| `rules/` | servicing-manual retrieval: BM25 + local embeddings in SQLite |
| `evals/` | runner, scorer, graders, SOP → test generator |
| `api/` | Endorse backend for the dashboard |
| `contracts/` | frozen shapes every module codes against |
| `data/` | seed policies, cases, servicing manual, hidden ground truth |
| `sops/` | the 5 procedures the agent follows |
| `web/` | dashboard (Vite + React + TS) |
| `references/` | approved mocks |

Docs: ARCHITECTURE.md · V1_PLUS.md · TASKS.md · EVALS.md · DESIGN.md · RULES.md · PROGRESS.md · DECISIONS.md · RESEARCH.md · TARGET.md
