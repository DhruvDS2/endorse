# Endorse

An agent that handles insurance policy changes end to end. It reads the customer's email, follows the company's rules, makes the change in a legacy admin panel through the browser, and proves the change landed before closing the case. Anything unclear goes to a person.

## How it works

No part grades its own work. A boss runs each case and splits it between two sub-agents, one that decides and one that types. An independent Judge audits the result at the end.

```
email ─► intake (Claude: email → form, a confidence per field; unsure fields go to a person)
            │
            ▼
   Endorse, the boss (plain code)
     ├─ Reader, sub-agent 1: opens the policy, records the old values, checks the SOP and
     │                       manual rules → plan (old → new), or escalate with a rule id
     ├─ Writer, sub-agent 2: stages the plan in the panel through the browser, quotes, asks to bind
     └─ checks every Writer attempt: code presses Bind & Issue, then a fresh-session read-back
        is compared with the plan → done / close the draft / retry once / escalate
            │
            ▼
   Judge: its own login and read-back, never sees anyone's reasoning → PASS / FAIL / UNSURE
```

| Role | Does | Never does |
|---|---|---|
| **Endorse** (boss) | Runs the case, checks the Writer, recovers from faults | Read the email or type in the panel |
| **Reader** | Reads the policy, decides what the rules allow, plans the change | Edit anything |
| **Writer** | Types exactly the plan, quotes, asks to bind | Decide what's allowed, or grade its own write |
| **Judge** | Audits the final answer with code checks | Read anyone's reasoning |

The **baseline** is one Claude loop with the same model and browser tools but none of these checks: it decides, types, binds and grades itself.

## Results

Claude Sonnet 5.5. Both agents get the same intake output for every case.

| | Endorse | Baseline |
|---|---|---|
| Original 40 cases | **120/120** (3 runs each) | 28/40 (1 run each) |
| Hard set: 20 unseen cases, 1 run each | 10/20 | 10/20 |
| Fault lab: 6 cases × 6 faults, 1 run each | **36/36** | 12/36 |
| Changes nobody asked for (original · hard · faults) | 0 · 15 · 0 | 13 · 21 · 3 |
| Duplicate writes | 0 | 9 |
| Wrong-policy writes | 0 | 0 |
| Correct escalations (original 40) | 30/30 | 9/17 |
| Cost per verified change (original 40, agent only, intake excluded) | **$0.033** | $0.063 |

The injected faults are slow pages, popups, timeouts, fake failures, fake successes and stale pages. In the Judge lab, the Judge catches 27/27 planted bad outcomes.

## Run

```
cp .env.example .env    # add ANTHROPIC_API_KEY
make setup              # python deps, playwright browsers, git hooks
make panel              # PolicyDesk 2004, the legacy panel, on :8001
make api                # backend on :8002
make web                # dashboard on :5173
make eval ARGS="--agent endorse --set hard --k 1"   # paid run, stops at SPEND_CAP_USD
make test
```

## Repo map

| Path | What |
|---|---|
| `agent/` | Endorse, Reader, Writer, Judge, baseline (hand-written) |
| `intake/` | email + attachments → structured request |
| `panel/` | PolicyDesk 2004: the fake legacy panel, rating and the fault lab |
| `rules/` | servicing-manual search: BM25 + local embeddings in SQLite |
| `evals/` | runner, scorer, graders, Judge lab |
| `api/`, `web/` | dashboard backend and UI |
| `data/`, `sops/` | synthetic policies, cases, ground truth, the manual and the 5 procedures |

More detail: `V1_PLUS.md` (agent roles), `EVALS.md` (case sets and scoring), `ARCHITECTURE.md`.
