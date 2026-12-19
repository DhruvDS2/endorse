# Tasks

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
| **L3** Data + cases | Sonnet | `data/` | 60 seed policies (5 states), 40 cases per EVALS.md from `templates/case/`, messy realistic emails, rendered license PNGs (some blurred), truth files validate against C1 |
| **L4** Intake | Sonnet | `intake/` | all 40 cases → valid C4 JSON with per-field confidence; accuracy reported, never tuned on test ids |

## Wave 2

| Lane | Model | Owns | Depends on | Done when |
|---|---|---|---|---|
| **L5** Eval runner + scorer | Opus | `evals/` | L1, L3 | `evals/run.py --agent {scripted,baseline,endorse} --model --faults` resets DB, runs cases, collects traces; `score.py` computes every EVALS.md metric; writes `results/*.json` + markdown table |
| **L6a** API + case view | Sonnet | `api/`, `web/` | L4, L5 | approved case view built to DESIGN.md; ledger + timeline modal read real traces; approve/fix/reject work |
| **L6b** Other pages | Sonnet | `web/` | L6a + **approved mocks** | Overview, Inbox, Review queue, Traces, Evals, SOPs, Policies, Fault lab, Settings |
| **L7** Pre-ship | Opus + 5 preship subagents | `web/`, `README.md` | L6b | run the `/preship` flow (below) |

## Dhruv's track (in order, parallel to the lanes)
1. Rewrite the 5 SOPs in `sops/` in your own words.
2. `agent/models.py`: `complete(messages, tools) → tool calls` (Anthropic adapter; interface stays model-agnostic).
3. `agent/loop.py` v0: observe → decide → act on one SOP, no faults. Freeze a copy as `agent/baseline.py`.
4. `agent/verify.py`: snapshot, pre-check, fresh-session read-back, diff.
5. `agent/recover.py`: one fault at a time — popup → timeout → false_fail → slow → stale.
6. `agent/planner.py`: SOP + request → steps + expected end state.
7. Swap `scripted_agent` for your loop in the eval runner. Run evals, fix, report.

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
