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

| Agent | Accuracy | Completion | Duplicate writes | Wrong-policy writes | Escalation precision | $/case |
|---|---|---|---|---|---|---|
| v0 naive loop (baseline) | – | – | – | – | – | – |
| Endorse · Haiku 5.5 | – | – | – | – | – | – |
| Endorse · Sonnet 5.5 | – | – | – | – | – | – |
| Endorse · Opus 5.5 | – | – | – | – | – | – |

_Filled in by `make eval`. Every run is reported, including bad ones._

Early check, not the full eval (Dec 20, Endorse v1 · Sonnet 5.5, dev cases C-0001 + C-0007 × 6 faults, k=1, one worker): 14/14 pass, 0 duplicate writes, 0 wrong-policy writes, $1.13 total, 25–54s per run. The v1+ agent (Reader / Writer / Judge) hasn't had a live run yet.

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
