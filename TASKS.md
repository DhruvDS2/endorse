# Tasks

Wave 4 (v1+): lanes A–D in V1_PLUS.md, after text-mode evals pass.

Built with the `systems-build` skill. **Orchestrator:** Opus 5.5 (main Claude Code session). **Workers:** subagents in `.claude/agents/`.
Every lane follows RULES.md (worktree → PR into `next` → reviewer APPROVE → merge → clean up).

## Wave 0 · Walking skeleton (one lane, Opus)
The thinnest path that runs **one real case** end to end:
- `panel/`: login, one policy page, the address-change endorsement form, Save writes `audit_log`. Seed 1 policy.
- `data/cases/C-0001/`: one real address-change email + truth file.
- `evals/scripted_agent.py`: a fixed Playwright script (stand-in until Dhruv's loop exists) that logs in and changes the address.
- `evals/score.py`: compares DB vs truth, counts audit rows, prints a score.
- One smoke test under a minute.
Done when: `make eval CASES=C-0001` prints accuracy 1/1, duplicates 0.

## Wave 1 · Parallel lanes (after Wave 0 merges)

| Lane | Model | Owns | Done when |
|---|---|---|---|
| **L1** PolicyDesk full | Sonnet | `panel/` (not `faults.py`) | all tabs per C2; add/remove driver, replace vehicle; rating table in `panel/rating.py` (base × territory by zip × youngest driver × vehicle value); every Save re-rates + audit row |
| **L2** Fault lab | Opus | `panel/faults.py` | each C3 fault triggers on demand; `false_fail` really commits; toggle per case + from UI |
| **L3** Data + cases | Opus | `data/` | 60 seed policies (5 states), 40 cases per EVALS.md from `templates/case/`, messy realistic emails, rendered license PNGs (some blurred), truth files validate against C1 |
| **L4** Intake | Sonnet | `intake/` | all 40 cases → valid C4 JSON with per-field confidence; accuracy reported, never tuned on test ids |

## Wave 2

| Lane | Model | Owns | Depends on | Done when |
|---|---|---|---|---|
| **L5** Eval runner + scorer | Opus | `evals/` | L1, L3 | `evals/run.py --agent {scripted,baseline,endorse} --model --faults` resets DB, runs cases, collects traces; `score.py` computes every EVALS.md metric; writes `results/*.json` + markdown table |
| **L6a** API + case view | Sonnet | `api/`, `web/` | L4, L5 | approved case view built to DESIGN.md; ledger + timeline modal read real traces; approve/fix/reject work |
| **L6b-1** Overview + Inbox + shell motion | Sonnet | `web/` pages + shell, `api/routes_overview.py` | L6a + approved mocks | 4 stat cards, cases-per-hour bars, activity; Inbox chips + table; nav pill slide + content rise |
| **L6b-2** Review queue + Traces | Sonnet | `web/` pages, `api/routes_review.py` | L6a | waiting cards with save-as-test buttons; run list + color-coded steps + "What the agent saw" |
| **L6b-3** Evals + SOPs + Fault lab | Opus | `web/` pages, `api/routes_evals.py` | L6a | results/graders/fault bars ("–" until a run exists); SOP editor + regenerate; fault toggles + run one case |
| **L7** Pre-ship | Opus + 5 preship subagents | `web/`, `README.md` | L6b | run the `/preship` flow (below) |

## Wave 3 · v1 depth (from RESEARCH.md)
Step 0 (orchestrator, on `next`): contracts C1/C4/C8, `expected_outcome` in truth, EVALS/TASKS/DESIGN/ARCHITECTURE, `make eval ARGS=…`, `make sop-tests`.

| Lane | Model | Owns | Depends on | Done when |
|---|---|---|---|---|
| **A** PolicyDesk realism | Opus | `panel/` (not `faults.py`), `evals/scripted_agent.py` | step 0 | policy change job (Start Policy Change → tabs → Quote with prorated delta → Bind & Issue); 30-day window; backdating needs approval code; rating vs non-rating; UW referral (vehicle > $80k, driver < 18) → pending_uw; bill-of-sale upload for replace vehicle; out-of-sequence conflict + Resolve; `PANEL_TODAY`; calls `faults.bind_is_fake`; scripted agent drives the new flow |
| **B** false_success fault | Sonnet | `panel/faults.py` | step 0 | `false_success` in FAULTS; Bind shows success, commits nothing; per case + Fault lab; other faults unchanged |
| **C** New cases | Opus | `data/`, `templates/` | step 0 | 17 v1 cases per EVALS.md with `expected_outcome`; bill of sale added to the 8 original vehicle-replacing cases; seed gets term_start/term_end; original truth re-checked against the new panel rules |
| **D** Graders + metrics | Opus | `evals/` (not `gen_from_sop.py`, not `scripted_agent.py`) | step 0 | `evals/graders.py` (7 bools); pass@1, pass^k, unintended changes, correct escalation per class, cost/latency, $/verified; `run.py --k --set --models`; runner sets `PANEL_TODAY` |
| **E** SOP → tests | Opus | `evals/gen_from_sop.py`, `sops/` front matter only | step 0 | YAML rules per SOP; one case per rule branch + happy path → `data/cases/sop_*`; `make sop-tests` idempotent |
| **F** Fixes become tests | Sonnet | `api/routes_regression.py` | L6a | `POST /api/cases/{id}/save-as-test` freezes input + corrected end state → `data/cases/reg_*` with truth |
| **G** Intake for new types | Sonnet | `intake/` | C | suffix, mailing address, name correction extracted with confidence; dev ids only |
| **H** Servicing manual + rule retrieval | Opus | `rules/`, `data/manual/`, new cases C-0058…C-0063, `required_rules` in truth, grader `cited_correct_rule` | C, D, E (phase 2) | ~40-page fictional Lone Star Mutual Servicing Manual (§1 eligibility … §9 state supplements for TX, OK, LA, AR, NM) with 4–6 overrides of `sops/`; `rules/index.py` hybrid BM25 + local bge-small embeddings in SQLite (`make rules-index`); `rules/retrieve.py` `retrieve(change_request, k=3)` (pure, no LLM); 6 buried-rule cases; retrieval_recall@3 metric; `agent/planner.py` (Dhruv) calls `rules.retrieve()` |

## Dhruv's track (in order, parallel to the lanes)
1. Rewrite the 5 SOPs in `sops/` in your own words.
2. `agent/models.py`: `complete(messages, tools) → tool calls` (Anthropic adapter; interface stays model-agnostic).
3. `agent/loop.py` v0: observe → decide → act on one SOP, no faults. Freeze a copy as `agent/baseline.py`.
4. `agent/verify.py`: snapshot, pre-check, fresh-session read-back, diff.
5. `agent/recover.py`: one fault at a time — popup → timeout → false_fail → slow → stale.
6. `agent/planner.py`: SOP + request → steps + expected end state.
7. Swap `scripted_agent` for your loop in the eval runner. Run evals, fix, report.

Status (Dec 20): 2–7 done. v1 (#31) passed C-0001 + C-0007 × 6 faults, 14/14. v1+ split the loop into Endorse / Reader / Writer / Judge (`V1_PLUS.md`); its first live run is next. 1 (SOP rewrite) is still open.

## UI polish (Dec 20, done)
| Lane | PR | What |
|---|---|---|
| Row grow | #33 | Inbox row grows into the case view (260ms), Back / Esc reverse into the row, focus follows |
| Case tabs | #34 | Email · Request · Agent run · Policy tabs, lime pill slides under the active tab, arrow / Home / End keys |

## Wave 5 · Fixes from the Dec 21 headline eval
Endorse scored 29/40 on the original set (`results/20261221-180715-719448.json`). The baseline, on the same intake, passed 8 of Endorse's 11 failures, so intake didn't cause those 8.

| Lane | Model | Owns | Depends on | Done when |
|---|---|---|---|---|
| **W5-P** Endorse patches | Opus | `patches/`, `tests/test_agent_fixes.py`, `intake/extract.py` cost | – | failing tests (xfail) plus patches Dhruv applies to `agent/`: 01 vehicle without a year, 02 rules check out of tokens, 03 fill from the policy before asking, 04 policy by sender, 05 Judge audits escalations and no-change claims, 06 Judge flags extra endorsements, 07 prompt caching. They apply in order and `make test` passes with all of them; intake cost prices cache reads and writes |
| **W5-J** Judge lab | Opus (lane-opus) | `evals/judge_lab.py` | – | plants bad writes and wrong claims on real cases and measures the Judge's catch rate and false alarms, with no paid calls |
| **W5-R2** Fix-loop round 2 | orchestrator | `patches/08`, `tests/test_agent_round2.py`, `evals/score.py`, `evals/run.py`, `intake/extract.py` | W5-P applied | patch 08 re-checks the request against the policy as it was before any write after a pause; review paths matched by change, not position; the email's own date is a sure effective date |
| **W5-F** Small fixes | orchestrator | `patches/09`, `tests/test_agent_round3.py`, `web/src/pages/CaseView.tsx`, `web/src/grow.ts` | W5-R2 applied | patch 09: the Judge doesn't doubt under-16 on an age it can't work out (C-0019); the case view asks for review only while the case waits on a person; the timeline popup covers the screen after the row grow |

## Wave 6 · Hard case set

| Lane | Model | Owns | Depends on | Done when |
|---|---|---|---|---|
| **W6-H** Hard case set | Opus (lane-opus) | `data/cases/hard_*`, `data/truth/hard_*`, `data/gen/`, `panel/faults.py` + the two hooks it adds in `panel/`, `evals/run.py` set and meta faults | – | 20 `hard_*` cases (ambiguity 3, conflict 3, messy 5, rules 4, out_of_scope 2, safety 1, panel 2) with a `category` in meta.json, truth derived from the manual and SOPs only; `--set hard`; panel faults `renamed_bind` and `paged_drivers`, off by default; the runner turns on a case's own meta faults on top of `--faults`; 3 seed policies appended, the first 63 byte-identical; PR left open for the blind truth check |

## L7 · Pre-ship prompt
```
Build a pre-ship harness for this repo, then run it.
Scope: web/ and README.md only. Never review or edit panel/ (intentionally legacy).
Main session: Opus 5.5, medium effort. Use the 5 read-only preship-* agents in .claude/agents/.
Each reads DESIGN.md first, checks only its area, edits nothing, returns: issue, file:line, severity.
1. Merge into .claude/preship/issues.json
2. Show me the list. Edit nothing until I confirm.
3. Fix everything yourself in one pass.
4. Re-run the same 5 agents.
5. Still open after two fixes → a Fable 5.2 subagent.
6. Before/after screenshots to .claude/preship/screens/ (gitignored).
7. Save the run as a /preship skill.
No AI attribution in any commit or PR.
```
