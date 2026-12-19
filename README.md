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
SOP planner  (SOP text + request → ordered steps + expected end state)
   │
   ▼
agent loop  (Playwright + model tools) on PolicyDesk 2004  ◄── Fault lab: slow, popup, timeout, false-fail save, stale
   │  per write: snapshot → pre-check → act → fresh-session read-back → diff
   ▼
verifier ── mismatch ──► recover once / escalate
   │
   ▼
closed case + trace
```

## Results

| Agent | Accuracy | Completion | Duplicate writes | Wrong-policy writes | Escalation precision | $/case |
|---|---|---|---|---|---|---|
| v0 naive loop (baseline) | – | – | – | – | – | – |
| Endorse · Haiku 5.5 | – | – | – | – | – | – |
| Endorse · Sonnet 5.5 | – | – | – | – | – | – |
| Endorse · Opus 5.5 | – | – | – | – | – | – |

_Filled in by `make eval`. Every run is reported, including bad ones._

## Run

```
cp .env.example .env    # add ANTHROPIC_API_KEY
make setup              # python deps, playwright browsers, git hooks
make panel              # PolicyDesk 2004 (legacy panel) on :8001
make api                # Endorse backend on :8002
make web                # dashboard on :5173
make eval               # full eval → results/
make test
```

## Repo map

| Path | What |
|---|---|
| `panel/` | PolicyDesk 2004, the fake legacy admin panel + rating + Fault lab |
| `agent/` | the agent loop, verifier, recovery, planner, model client (hand-written) |
| `intake/` | email + attachments → ChangeRequest |
| `evals/` | runner + scorer |
| `contracts/` | frozen shapes every module codes against |
| `data/` | seed policies, cases, hidden ground truth |
| `sops/` | the 5 procedures the agent follows |
| `web/` | dashboard (Vite + TS) |

Docs: ARCHITECTURE.md · TASKS.md · EVALS.md · DESIGN.md · RULES.md · TARGET.md
