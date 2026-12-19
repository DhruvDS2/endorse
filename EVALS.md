# Evals

## Dataset
- 40 cases across 5 SOPs: address (10), add driver (10), remove driver (6), replace vehicle (6), combined (8).
- ~8 built to hand off to a human, two kinds:
  - **Rule-blocked → escalate the whole case, change nothing:** name doesn't match the policy, out-of-state move, lienholder on new car, conflicting dates. Truth: `should_escalate` true, policy unchanged, endorsement delta 0.
  - **Field review → pause only the unclear change:** blurry license, missing DOB. Clear changes go through first; the eval runner answers the review with the truth value; the paused change is then applied as its own endorsement. Truth: `expected_review_fields` lists the fields, end state is after the human fix, endorsement delta counts both endorsements.
- Each case × 5 fault conditions: `none`, `slow`, `popup`, `timeout`, `false_fail` → 200 runs.
- Split: odd case ids = dev (tune on these), even ids = test (report these).

## Metrics
| Metric | Definition |
|---|---|
| Accuracy | final DB state for the policy == truth, every field |
| Completion | case closed (done or correctly escalated), no crash or hang |
| Duplicate writes | `audit_log` rows repeating an already-applied change. **Target 0** |
| Wrong-policy writes | any write to a policy that isn't the case's. **Target 0** |
| Escalation precision / recall | escalated vs `should_escalate` in truth |
| Review recall | paused for review on every field in `expected_review_fields` |
| Cost · steps · time per case | from traces |

## Baselines and comparisons
- **Scripted agent** (Wave 0): sanity check for the pipeline, not a real baseline.
- **v0 naive loop** (`agent/baseline.py`): same model, no pre-check, no read-back, no recovery. The headline comparison.
- **Model comparison:** Endorse with Haiku 5.5, Sonnet 5.5, Opus 5.5 as the worker.

## Integrity rules
- Only `evals/score.py` reads `data/truth/` and the panel DB. Nothing in `agent/` or `intake/` imports either.
- Scores are computed in code. An LLM never grades.
- Never tune prompts on test ids.
- Every DB starts from a fresh snapshot per run.
- Report every run, including bad ones. A perfect first result means: check the checker.
- Report cost for any run that calls the API.
