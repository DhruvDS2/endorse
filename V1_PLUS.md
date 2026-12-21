# Endorse v1+ plan

v1 (built): one agent, text mode, PolicyDesk Web, self-check by read-back.
v1+ (this plan): four roles, two ways to see, two legacy systems, an independent Judge.

## Agents

| Role | Job | Sees | Never does |
|---|---|---|---|
| **Endorse** (boss) | Runs the case, hands work out, grades every Writer attempt, recovers from faults | Plans, Writer attempts, its own read-backs | Read the email or type in PolicyDesk itself |
| **Reader** (sub-agent 1) | Reads the request, opens the policy, records old fields, checks SOP + manual rules, outputs the plan: old → new | Request (from intake), PolicyDesk | Edit anything |
| **Writer** (sub-agent 2) | Stages exactly the planned change, quotes, calls `bind` (code presses Bind & Issue) | Goal + the current page | Decide if a change is allowed, grade its own write |
| **Judge** | Audits Endorse's final answer: PASS / FAIL (to a human) / UNSURE (flag) | Request, old fields, Endorse's claim, **its own** fresh read-back | Read anyone's reasoning or reuse their readings |

Grading chain: Endorse grades the Writer (in the moment: quote check, read-back, recover). The Judge grades Endorse (at the end: is the outcome true, and was the decision right?).

Judge checks:
- code: every requested change present, nothing else changed, no duplicate driver/vehicle/endorsement, claimed endorsement ids exist with the right effective date, escalated means untouched
- Claude: only when a field differs in a way code can't settle ("Lane" vs "Ln")

## Files (agent/)

| File | Role |
|---|---|
| `loop.py` | Endorse (`run_case` entry point, unchanged contract C7) |
| `reader.py` | Reader |
| `writer.py` | Writer + observe/act/tools |
| `judge.py` | Judge |
| `planner.py`, `verify.py`, `recover.py`, `models.py`, `trace.py` | shared |
| `baseline.py` | naive v0, unchanged behaviour |

## Next lanes (after text-mode evals)

- **A. PolicyDesk Terminal**: canvas-drawn 80×24 green screen, F-key flow, same DB and rules (mock first)
- **B. Vision eyes**: screenshot → Claude computer-use tool → click/type/key; Writer and Reader can use either eyes
- **C. Vision read-back**: read the screen into fields twice, trust only if both agree; Judge keeps its code diff
- **D. Evals**: `--mode text|vision --system web|terminal`; table of accuracy, duplicates, $/case, time; plus Endorse-caught-Writer, Judge-caught-Endorse and Judge error rates

## New metrics

- Writer first-try accuracy
- Endorse catches: Writer mistakes fixed or escalated
- Judge catches: Endorse answers the Judge failed
- Judge false alarms: Judge FAIL on a case truth marks correct
