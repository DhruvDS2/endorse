# Future plans

Where Endorse stands, and what to do when we come back to it.

## Where it stands (Dec 22 2026)

- **v1 is finished.** On Sonnet 5.5:
  - original 40 cases: Endorse 120/120 (3 runs each), baseline 28/40
  - fault lab: Endorse 36/36, baseline 12/36
  - 20 unseen hard cases: Endorse 10/20, baseline 10/20
- **Everything is shipped:** GitHub `main` has the final README, the portfolio card is live with its stats, and the X thread is posted.
- **Budget:** eval spend stopped at $10.85 of the $20 cap.
- **The weak spot is unseen cases.** The hard set's failures are the starting point below.
- **The same plan lives in TASKS.md** as Wave 7, so each lane can be run with `/lane`.

## The plan: Wave 7 · Scale (planned Dec 22 2026, not started)
Endorse v1 is done: original 40 at 120/120, the fault lab at 36/36, the hard set at 10/20 (the same as the baseline). The plan scales it four ways, in order:
1. right on unseen cases
2. measured wider
3. running live at volume, behind an API
4. working on more legacy systems

`agent/` stays hand-written: fixes ship as `patches/NN-*.patch` plus a failing test, and Dhruv applies them. Paid runs keep the ledger rule from Wave 5: print the estimate first, and stop at the cap. At current rates Endorse costs about $0.03 a run, the baseline about $0.043, and intake $0.0135 an email.

### Phase A · right on unseen cases

| Lane | Model | Owns | Depends on | Done when |
|---|---|---|---|---|
| **W7-A1** Hard-set fixes | Opus | `patches/10+`, `tests/test_agent_round4.py`, `intake/` | – | A patch plus a failing test for each of the 6 gaps from the hard set:<br>(1) an ambiguous driver or car asks a person "which one" instead of escalating `target_not_found` (hard_01, 03)<br>(2) a document that passes its check digit beats a typed value that doesn't (hard_05)<br>(3) the signer is checked, not just the From address (hard_11)<br>(4) a cancellation, or instructions injected into the email, escalate the whole email (hard_16, 18)<br>(5) the email's own date reaches the agent: a C4 contract change, so Dhruv approves it first (hard_07, 08)<br>(6) controls are found by role, not exact label, and every page of a list is read (hard_19, 20) |
| **W7-A2** Hard set 2 | Opus (lane-opus) | `data/cases/hard2_*`, `data/truth/hard2_*` | – | 20 more unseen cases across the same 7 categories, built **before** A1 is applied. Blind truth check by a second agent; disagreements go to Dhruv. Never tuned on: this is the new held-out number |
| **W7-A3** Re-measure | orchestrator | `results/` | A1 applied, A2 | hard and hard2 at k=3 for Endorse, k=1 for the baseline (about $6). Target: hard ≥ 16/20 with the original 40 still at 120/120. Report hard2 as-is, even if it's lower |

### Phase B · measure wider

| Lane | Model | Owns | Depends on | Done when |
|---|---|---|---|---|
| **W7-B1** Full case sets | orchestrator | `results/` | A1 applied | C-0041…C-0063 (v1 and buried-rule cases) and the 56 `sop_*` cases on the patched agent, k=1 (about $3) |
| **W7-B2** Model sweep | orchestrator | `results/` | B1 | Haiku 5.5 and Opus 5.5 on the original 40 and the hard set: accuracy vs $/change per model. Try mixed roles too: a cheaper model for intake and the Writer, Sonnet for the Reader's rules decision |
| **W7-B3** Regression gate | Sonnet | `api/routes_regression.py`, `data/cases/reg_*`, CI | – | every reviewer fix saved as a `reg_*` case. A PR that touches `agent/` or `patches/` runs `--set regression` and fails on any regression vs the last results |
| **W7-B4** Cost controls | Sonnet | `intake/`, `evals/run.py` | – | intake goes through the Batch API, since it isn't interactive. Results record the cache-hit rate and $/change per role, and a per-case budget aborts runaway runs |

### Phase C · run it live

| Lane | Model | Owns | Depends on | Done when |
|---|---|---|---|---|
| **W7-C1** Live runner | Opus | `worker/` (new), `api/`, `web/` | – | a "New email" box (and later an inbox) sends a case through intake and Endorse against the live panel on :8001. `ask_human` blocks on the reviews table and resumes when a reviewer answers in the Review queue. The trace streams into the case view |
| **W7-C2** Email ingest | Sonnet | `worker/` | C1 | an IMAP or webhook mailbox becomes cases, deduped by Message-ID, with attachments stored next to the case |
| **W7-C3** Concurrency | Opus | `worker/` | C1 | N workers, each with its own browser session. A per-policy lock in the worker (a real legacy system won't have one) means two cases never write the same policy at once. Idempotency keys are persisted, not kept in memory, so a crash-restart can't double-write |
| **W7-C4** Durable state | Opus | `worker/`, Postgres | C3 | job state and a checkpoint after each step live in Postgres. A crashed case resumes mid-run, with the read-back deciding whether its last write landed |
| **W7-C5** Ops view | Sonnet | `web/`, `api/` | C1 | live Judge FAIL/UNSURE rate, escalation rate, $/change and p50/p95 time per case. A rising Judge FAIL rate raises an alert |
| **W7-C6** Endorse API | Opus | `api/v1/` (new), `worker/` | C1 | A public API in front of the worker:<br>• `POST /v1/requests`: an email plus attachments, with an `Idempotency-Key` header, returns `202 {case_id}`<br>• `GET /v1/requests/{id}`: the status (queued / running / needs_review / done / escalated), endorsement ids, Judge verdict, cost and a trace link<br>• `POST /v1/requests/{id}/answers`: a person's answers resume a paused case<br>• webhooks on done / escalated / needs_review<br>• API keys with a rate limit and a spend budget per key, plus OpenAPI docs<br>• an MCP server over the same endpoints, so other agents can call Endorse as a tool<br>• public docs on Mintlify: the API reference generated from FastAPI's OpenAPI spec, plus a quickstart (post an email, poll it, answer a review, receive a webhook)<br>Done when posting a hard-set email over HTTP gives the same outcome as the eval runner, and re-posting with the same key returns the same case without a second run |

### Phase D · more legacy systems (the lanes in V1_PLUS.md)

| Lane | Model | Owns | Depends on | Done when |
|---|---|---|---|---|
| **W7-D1** PolicyDesk Terminal | Opus | `panel_terminal/` | – | an 80×24 green-screen version on the same DB and rules, with an F-key flow and the same fault lab |
| **W7-D2** Vision eyes | Opus | `patches/` | D1 | the Reader and Writer can act from screenshots (computer use), on web and on the terminal |
| **W7-D3** Vision read-back | Opus | `patches/` | D2 | the screen is read into fields twice, and the result is trusted only if both readings agree. The Judge keeps its code diff. Evals run in text vs vision × web vs terminal |

### Housekeeping

| Lane | Model | Owns | Depends on | Done when |
|---|---|---|---|---|
| **W7-H1** Rule follow-ups | Haiku | `.claude/settings.json`, `Makefile` | – | Edit/Write deny rules for `agent/reader.py`, `writer.py`, `judge.py`, `trace.py`. `make check-attribution` exits non-zero when it prints anything |

## Also open

- **Portfolio project page write-up.** The Endorse page on dhruvsharma.dev has empty `problem`, `built`, `howItWorks` and `next` fields (`portfolio-simple/content/site.ts`). These drafts match the Faxtract and Kindling style:

```ts
problem: "Service desks retype policy changes into legacy admin panels by hand. An agent on the same panel can misread a rule, edit the wrong field, or trust a save that never landed.",
built: "A plain-code boss that splits each case between two Claude sub-agents, a Reader that decides and a Writer that types, plus an independent Judge, run on a mock legacy panel with a fault lab. Synthetic data only.",
howItWorks: "Intake turns the email into a typed request with per-field confidence, and anything under 0.85 goes to a person. The Reader runs code gates and BM25 + embedding retrieval over the servicing manual before Claude decides. The Writer drives Playwright but never presses Bind & Issue; code does, after checking the quote, then diffs a fresh-session read-back against the plan. The Judge logs in separately and never sees anyone's reasoning.",
next: "Closing the hard set's gaps: reading attachments, asking which driver or car is meant, spotting who really wrote the email, and surviving panel changes.",
```

- **The explainer page.** `endorse-project-explained.html` in this folder is the long-form walkthrough. It isn't committed, the same as Faxtract's.
