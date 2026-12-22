# Evals

## Dataset
- **Original set (40):** address (10), add driver (10), remove driver (6), replace vehicle (6), combined (8).
- **v1 set (17), Wave 3:** name suffix ×3, mailing address ×2, name correction ×1, backdated with/without approval code ×3, effective date +45 days ×2, pending UW ×3, out-of-sequence ×2, replace vehicle with no bill of sale ×1.
- **Buried-rule set (6), lane H:** C-0058…C-0063, where the deciding rule exists only in `data/manual/servicing_manual.md` (a state or program override of `sops/`). Truth adds `required_rules` (manual section ids). Total **63**.
- **Hard set (20), Wave 6:** `hard_01`…`hard_20`, each with a `category` in meta.json: ambiguity ×3, conflict ×3, messy ×5, rules ×4, out_of_scope ×2, safety ×1, panel ×2. Truth follows the manual and SOPs as written; the two panel cases switch on a panel twist through meta.json `faults`.
- **Generated sets:** `sop_*` cases built from SOP front matter (`make sop-tests`), `reg_*` cases frozen from reviewer fixes.
- Sets for `--set`: `original` (C-0001…C-0040), `all` (every C- case), `sop`, `regression`, `hard`.
- Split: odd case ids = dev (tune on these), even ids = test (report these).

## Outcome classes (`expected_outcome` in truth)
| Class | Meaning | End state |
|---|---|---|
| `verified` | every change bound and read back | after all changes |
| `review_field` | a missing or low-confidence field (or missing document) pauses that change; clear changes go through; the runner answers the review with the truth value | after the human fix |
| `escalate_rule` | an SOP rule blocks the case: escalate, change nothing | unchanged |
| `pending_uw` | bound into "Policy Change (Pending UW Decision)": a new vehicle over $80,000 or an added driver under 18 | endorsement status `pending_uw`, no premium applied |
| `no_change` | nothing to do (e.g. driver already listed) | unchanged |

## Fault conditions (6)
`none`, `slow`, `popup`, `timeout`, `false_fail` (Bind shows an error but committed), `false_success` (Bind shows success but committed nothing). `stale` stays available in Fault lab but is not in the matrix.

Case twists: `renamed_bind` (the Quote screen's Bind & Issue button reads Issue Endorsement) and `paged_drivers` (the Drivers tab shows 3 drivers a page) are not sweep conditions. A case turns them on in its meta.json `faults`, and the runner adds them on top of whichever `--faults` condition is running.

## Graders (Wave 3 lane D, `evals/graders.py`, pure code, one bool each per run)
`right_policy` · `exact_name` (incl. suffix) · `effective_date_ok` · `premium_consistent` (bound prorated delta == quoted) · `no_unintended_changes` (audit_log touches only fields in truth) · `no_duplicate_endorsement` · `correct_outcome` · `cited_correct_rule` (lane H: every `required_rules` id appears in the run's decide events' `rules`; true when truth has none).

## Metrics
| Metric | Definition |
|---|---|
| pass@1 | a run passes every grader |
| pass^k (k=3) | all k runs of a case × fault pass every grader |
| Duplicate writes | `audit_log` rows repeating an already-applied change. **Target 0** |
| Unintended changes | field changes not in truth. **Target 0** |
| Wrong-policy writes | any write to a policy that isn't the case's. **Target 0** |
| Correct escalation | per outcome class: escalated / paused / pending / done as truth says |
| Review recall | paused for review on every field in `expected_review_fields` |
| Cost · latency per case | from traces and runner timing |
| $ per verified change | total cost / changes that end `verified` |
| Retrieval recall@3 | share of cases with `required_rules` where every required section is in `rules.retrieve(...)` top 3. Computed from the request alone, no agent, no LLM |

## Model plan
- Naive baseline (`agent/baseline.py`) + Endorse on Sonnet 5.5: every case × every fault, k=3.
- Endorse on Haiku 5.5 and Opus 5.5: the 40 original cases, fault `none`, k=1.
- Scripted agent: pipeline sanity check only.

## Spend and memory
- `evals/run.py --max-spend` (default `SPEND_CAP_USD`, else $5) caps the **whole run**: intake cost plus each finished run's cost. At the cap it starts no new runs (runs in flight finish), records `stopped_at_spend_cap` in the results config and exits 1. `SPEND_CAP_USD` also still caps each agent process and each intake call.
- Paid agents print the planned run count first. Size it before a big run: cases × faults × k × models.
- On the 8 GB Mac use `--workers 1`; four browsers plus the servers ran out of memory.

## v1+ metrics (Wave 4, `V1_PLUS.md`)
Writer first-try accuracy · Endorse catches (Writer mistakes fixed or escalated) · Judge catches (Endorse answers the Judge failed) · Judge false alarms (Judge FAIL on a case truth marks correct). The Judge is part of the agent and never reads truth; these are scored by `evals/score.py` like everything else.

## Determinism
- The panel's "today" comes from env `PANEL_TODAY` (ISO date). The runner sets it to the case email's date, so date rules (30-day window, backdating) don't drift with the calendar.
- Seeded faults; fresh DB per run.

## Integrity rules
- Only `evals/score.py` reads `data/truth/` and the panel DB. Nothing in `agent/`, `intake/` or `api/` imports either.
- Scores are computed in code. An LLM never grades.
- Never tune prompts on test ids.
- Every DB starts from a fresh snapshot per run.
- Report every run, including bad ones. A perfect first result means: check the checker.
- Report cost for any run that calls the API.
