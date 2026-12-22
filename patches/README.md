# Patches for agent/ (lane W5-P)

Fixes for the failures in the Dec 21 headline eval. Endorse scored 29/40 on the original set
(`results/20261221-180715-719448.json`). `agent/` is Dhruv's, so the fixes are patches he applies himself.

Each patch also deletes the `xfail` markers on its own tests in `tests/test_agent_fixes.py`, so once it's applied
those tests are ordinary passing tests. No test calls a model: the LLM is a fake, the Judge's read-back is
monkeypatched, and patch 04's test drives a real local panel through Chromium.

## Apply

```sh
for p in patches/0*.patch; do git apply "$p" || break; done
make test
```

Apply them in numeric order. This was checked on the lane HEAD:

| Patch | `git apply --check` on its own | Needs first |
|---|---|---|
| 01 | yes | — |
| 02 | yes | — |
| 03 | yes | 01 for the vehicle cases (it looks the vehicle up with 01's matching) |
| 04 | yes | 03 so C-0008 doesn't also stop to ask for `policy_id` |
| 05 | yes | 01 for the year-less `target_not_found` re-check |
| 06 | no: edits lines 05 rewrites | 05, and 03 (uses `fill_from_policy`) |
| 07 | no: edits lines 02 and 05 change | 02 and 05; its cost test needs the intake cost fix already committed on this branch |

After each patch in order, `tests/test_agent_fixes.py` stays green: 14, 18, 32, 33, 50, 52 and then 55 tests pass,
with the rest still xfail. With all seven applied, `make test` passes: 942 passed, 1 skipped.

The case results below are predictions from the code, the traces and the intake output. No paid run was made.

**Judge lab with all seven applied** (`python -m evals.judge_lab`, fake LLM, $0):

| | Catch rate | False alarms |
|---|---|---|
| Before (W5-J) | 19/27 | 4/14 |
| After | 27/27 | 3/14 |

- 21 of the 27 catches are FAIL and 6 are UNSURE. The UNSURE ones are the split and double-bound endorsements, the
  escalations that cite no rule, and the false `target_not_found` escalations.
- The 3 false alarms left are the formatting controls, which FAIL because the lab's fake LLM always says the two
  values differ.
- The real false alarm before, a correct C-0006 replacement that FAILed for want of an old year, is gone with 01.

---

## 01 · vehicle without a year

- **Files:** `agent/verify.py`.
- **Change:** `find_vehicle` matches by VIN, else by year, make and model. When intake couldn't read the old year
  (`old_year is None`), it matches on make and model alone. Callers still need exactly one match:
  `planner.gates` escalates `target_not_found` on 0 or 2+. The Judge's `verify.predict` uses the same function, so
  it no longer predicts that the old car stays.
- **Cases:** C-0006, C-0027, C-0031, together with 03. Intake marks `old_vin` missing whenever the old year is
  unknown, so with 01 alone these cases get past the gate but then stop to ask a human for `old_vin`. 03 fills it
  from the one matching vehicle.
- **C-0036** (expected `escalate_rule`, reason `backdated_without_approval`) passed before only because this same
  gate escalated it as `target_not_found`. The email names the Forester with no year or VIN. The policy has exactly
  one Subaru Forester, so after 01 the gate lets it through, and 03 fills in its VIN. The email is dated 12/18 and
  asks for 12/17 with no approval code. The eval runs the panel with `PANEL_TODAY` set to the email date, so at Start
  Policy Change PolicyDesk returns ERR 0x32. The Writer stops with `backdated_without_approval` and closes the draft.
  If decide's model escalates the backdating first, as it did on C-0020, the result is the same. Either way C-0036
  still escalates with nothing written, now for the reason the truth file gives, and 05's Judge passes it
  (a known escalation rule, policy unchanged).
- **Tests:**
  - `test_01_vehicle_without_a_year_matches_on_make_and_model`
  - `test_01_gate_lets_a_yearless_replacement_through[c0006, c0027, c0036]`
  - `test_01_judge_passes_a_correct_yearless_replacement`
  - Plain guards that pass before and after: `test_01_two_of_the_same_make_and_model_still_escalate` (C-0034's
    two Malibus) and `test_01_a_year_still_has_to_match`.

## 02 · the rules check runs out of tokens

- **Files:** `agent/models.py`, `agent/planner.py`, `agent/judge.py`.
- **Change:**
  - `Call.stop_reason` is set from the response.
  - In `Claude.complete`, a reply with no tool call and `stop_reason == "max_tokens"` is asked again once with
    `RETRY_MAX_TOKENS = 16000`, with the same messages and no nudge. Any other reply without a tool call still gets
    the text nudge.
  - `planner.decide` uses `DECIDE_MAX_TOKENS = 4096`.
  - If there's still no decision, it escalates under its own rule id, `no_decision`, and the Reader's reason reads
    `no_decision: model gave no decision`.
  - decide's trace event ends with `(stop_reason …)`.
  - `judge.all_same` goes from 300 to 2048 tokens and also logs `stop_reason`.
  - The model and effort are unchanged.
- **Why these numbers:**
  - Sonnet 5.5 thinks adaptively when no `thinking` parameter is sent (effort defaults to high), and thinking
    counts against `max_tokens`.
  - From the Dec 21 traces (cost minus input price), the 28 decide calls that returned a decision used 193–600
    output tokens, median about 430. Two of them, C-0007 and C-0014, stopped at exactly 600. Five ran out twice:
    C-0009, C-0018, C-0023, C-0034 and C-0039.
  - 4096 is almost 10 times the median. `max_tokens` is a ceiling, and billing counts only the tokens produced, so
    the headroom costs nothing unless it's used.
  - 16000 is the usual ceiling for a non-streaming call. It stays under the SDK's non-streaming timeout guard, so
    the code doesn't have to switch to streaming.
  - `all_same` is a short yes/no, but its thinking counts against the cap in the same way.
- **Cases:** C-0009, C-0039 and C-0023. C-0023 still pauses on `changes.1.dob` and binds two endorsements, which is
  what the truth file wants. C-0034 also needs 03.
- **Risk, C-0018 (expected `escalate_rule`, `vin_check_digit_fails`):** it passed only because decide ran out of
  tokens. Intake reads the new VIN correctly but caps its confidence at 0.4 because the check digit fails, so
  `changes.0.new_vin` is listed under "a human will fill these". decide's prompt tells the model not to escalate for
  those fields, and PolicyDesk checks only the VIN's length. So after 02 the likely path is: proceed, ask a human for
  the VIN, bind it, and fail. See the follow-ups for a code gate.
- **Tests:**
  - `test_02_a_reply_cut_off_at_max_tokens_is_retried_with_more_room`
  - `test_02_decide_gives_the_model_room_to_think`
  - `test_02_no_decision_escalates_under_its_own_rule_and_logs_why`
  - `test_02_judge_formatting_check_has_room_to_think`
  - Plain guard: `test_02_a_reply_with_no_tool_call_still_gets_the_nudge`.

## 03 · fill from the policy before asking

- **Files:** `agent/planner.py` (`fill_from_policy`, `target_fields`), `agent/reader.py` (calls it right after
  reading the old fields, before the gates; traces `reader: settled from the policy record`).
- **Change:** before anyone is asked, low-confidence or missing fields that the policy record can settle are
  settled, in code, with no LLM:
  - `policy_id` and `requester_email` confirm each other when the policy's insured email is the sender's.
  - The driver being removed or renamed (`first`/`last`, `driver_first`/`driver_last`) and the vehicle being
    replaced (`old_vin`/`old_year`/`old_make`/`old_model`) are looked up with what intake read, using
    `find_driver` and `find_vehicle`. When exactly one matches, blank fields are filled from it, and unsure values
    are settled only if the record agrees.
  - It never overwrites a value the record contradicts.
  - It never fills anything new: an address, an added driver's fields, a new VIN or a date.
  - A settled path gets confidence 1.0 and leaves `missing`, so `review_paths` and decide's prompt both drop it.
- **Attachments:** `request.documents` holds only file paths (doc type to image). Nothing has been extracted from
  them, so reading one would mean an LLM or OCR call. The one rule that's straightforward already exists:
  `documents.bill_of_sale` is asked for only when no bill of sale is attached.
- **What it does on the 40 Dec 21 requests** (simulated on the seed policies with all patches applied):

| Case | Expected | Asked before | Settled | Still asked |
|---|---|---|---|---|
| C-0003 | verified | changes.0.last | changes.0.last (Whitfield) | — |
| C-0005 | review_field | changes.0.license_no, policy_id | policy_id | **changes.0.license_no** |
| C-0006 | verified | changes.0.old_vin, policy_id | both | — |
| C-0008 | verified | policy_id, effective_date | policy_id | effective_date (see 04) |
| C-0012 | escalate_rule | changes.0.last, effective_date | changes.0.last | effective_date (the case still escalates) |
| C-0014 | review_field | changes.1.license_no | — | **changes.1.license_no** |
| C-0018 | escalate_rule | changes.0.new_vin | — | changes.0.new_vin (see 02) |
| C-0019 | escalate_rule | effective_date | — | effective_date (the gate escalates first) |
| C-0022 | verified | changes.0.last | changes.0.last (Castellanos) | — |
| C-0023 | review_field | changes.1.dob | — | **changes.1.dob** |
| C-0024 | review_field | changes.0.dob | — | **changes.0.dob** |
| C-0026 | escalate_rule | changes.1.last | changes.1.last | — (the case still escalates) |
| C-0027 | verified | changes.0.old_vin, changes.0.old_make | both | — |
| C-0031 | verified | changes.1.old_vin | changes.1.old_vin | — |
| C-0034 | verified | changes.1.last | changes.1.last | — |
| C-0035 | verified | changes.0.last | changes.0.last (Dunaway) | — |
| C-0036 | escalate_rule | changes.0.old_vin | changes.0.old_vin | — (escalates on ERR 0x32, see 01) |

- **The four review_field cases all still pause on their field.** None of these fields can be settled, because
  each belongs to a driver being added. C-0005 no longer also asks for `policy_id`. In the Dec 21 run that was an
  extra question ("asked about policy_id (not a review field)"); the case passed anyway.
  - C-0023's truth file says `changes.0.dob` while intake indexes the driver as change 1. That's an ordering
    difference between intake and truth, not something the agent can fix. The score details will keep printing
    "never paused on changes.0.dob".
- **The loop still splits on a genuine pause.** It binds the clear changes, asks, then binds the paused ones, for
  two endorsements. That's the combined SOP's "apply the clear changes, pause that one", and the truth files for
  C-0014 and C-0023 expect 2. C-0022 split only because of an unneeded question about Natalie's last name. With 03
  it isn't asked, and the case binds once. `loop.py` isn't touched for this.
- **Cases:** C-0003, C-0022 and C-0035. Also C-0006, C-0027 and C-0031 with 01, and C-0034 with 02.
- **Tests:**
  - `test_03_the_record_answers_what_intake_was_unsure_of` (7 cases)
  - `test_03_real_review_fields_still_pause` (C-0005, C-0014, C-0023, C-0024)
  - `test_03_an_ambiguous_or_contradicted_record_settles_nothing` (two Natalies; a guessed "Smith" vs Neil
    Dunaway; two year-less Malibus)
  - `test_03_c0022_binds_as_one_endorsement`
  - `test_03_reader_settles_from_the_record_before_asking`

## 04 · find the policy by the sender

- **Files:** `agent/reader.py`.
- **Change:** with no policy number, the Reader searches PolicyDesk for `requester_email`. Policy search matches on
  id, name or email. The Reader proceeds only when the results list exactly one policy; otherwise it escalates as
  before, with the same reason ("no policy number to work on"), and the trace logs what the search returned. The
  `wrong_requester` gate still checks that the insured email matches exactly once the policy is open, so a loose
  substring match can't get through.
- **Cases:** C-0008 finds LSM-2186296 (Brooke Ochoa) instead of escalating. **It still won't pass:** intake rated
  the effective date 0.8, below the 0.85 bar. The email gives no date, so intake used the Date header, and the SOP
  default `no_effective_date` says to use the email's date. So the agent stops to ask for `effective_date`, and the
  case ends as review_field instead of verified. The agent can't check the Date header, because the request doesn't
  carry it. The fix belongs in intake: rate a Date-header effective date for an undated request as sure, or let
  `build_request` set it. Without 03, it would also ask for `policy_id`.
- **Tests:**
  - `test_04_no_policy_number_but_the_sender_is_the_insured` (live panel and Chromium)
  - Plain guard: `test_04_no_policy_number_and_no_single_match_still_escalates` (no match, many matches, no sender)

## 05 · the Judge audits escalations (and no-change claims)

- **Files:** `agent/judge.py`, `agent/loop.py`, `agent/reader.py`, `agent/writer.py`, `agent/planner.py`.
- **Signature:** `Judge.audit(self, request, before, status, bound_ids, rules=())`. `rules` takes rule ids only.
- **What Endorse passes:** `loop.py` passes the rule ids Endorse cited, and nothing else, as V1_PLUS.md requires:
  - `Plan.rules`, which is decide's `sop_rules`: the code-gate id, the model's SOP ids, or `no_decision`
  - `[gates.rule]` after a human's answer trips a gate
  - the Writer's rule when PolicyDesk refuses the date: `Writer.write` now returns
    `("stopped", reason, rule_ids)`, with `[]` for the Writer's free-text escalate and for "gave up"
  - `[]` for "write landed but doesn't match" and "hasn't landed after a retry"
  `endorse()` returns `(reason, rule_ids)` when it has to escalate.
- **Escalated, policy unchanged:**
  - **UNSURE** when no cited id is an escalation rule. That covers `no_decision`, Writer errors, free text, and a
    rule whose SOP outcome isn't escalate.
  - **Known escalation rules:** every SOP front-matter rule with `outcome: escalate_rule` (13 ids), plus the
    escalating code gates, `GATE_RULES = wrong_requester, driver_under_16, target_not_found`, from
    `planner.gates`. That's 14 ids in all; `planner.escalation_rules()` reads them from `sops/`.
  - **Stricter than the brief:** the brief said every SOP rule id. I left out ids whose SOP outcome is proceed,
    pause or pending (`has_own_policy`, `missing_dob`…), because an escalation citing only one of those is itself
    suspect. Every escalation that passed in the Dec 21 run cites an escalate rule, except C-0018's lucky
    "model gave no decision", which is now UNSURE.
  - **Re-checks on its own read-back:**
    - `wrong_requester`: the sender is the insured → UNSURE.
    - `target_not_found`: every driver or vehicle the request names is on the policy exactly once, by the same
      `find_driver` and `find_vehicle` (01's matching) → UNSURE. This is the C-0006 failure.
    - `driver_under_16`: no driver being added is under 16 on the effective date → UNSURE. This one comes from the
      request rather than the read-back, so it goes a little beyond the brief.
  - Otherwise **PASS**.
  - Escalated with the policy changed is **FAIL**, as before.
- **"Done" with no endorsement (a no-change claim), from the Judge lab:**
  - Before, any unchanged policy passed.
  - Now it's **PASS** only if every requested change is already true: predict the request on the old fields
    (minus adds already listed), and the policy must equal that.
  - Otherwise **FAIL**, or **UNSURE** if the only differences are formatting the LLM calls the same.
  - This catches the lab's false-no-change scenarios on C-0013 and C-0030.
- **Tests:**
  - `test_05_an_escalation_citing_no_escalation_rule_is_unsure` (`no_decision`, none, free text, `has_own_policy`)
  - `test_05_an_escalation_citing_a_sop_rule_passes`
  - `test_05_wrong_requester_is_checked_on_the_judges_own_read`
  - `test_05_target_not_found_is_checked_with_the_same_matching`
  - `test_05_a_no_change_claim_fails_when_the_request_is_not_on_the_policy` (C-0013 add, C-0030 remove, an address)
  - `test_05_writer_stop_carries_the_rule_id`
  - `test_05_endorse_hands_the_judge_rule_ids_only`: spies on `Judge.audit`, checks the ids arrive and Endorse's
    reason doesn't
  - Plain guard: `test_05_a_no_change_claim_passes_when_the_request_is_already_true`.

## 06 · the Judge flags extra endorsements

- **Files:** `agent/judge.py`.
- **Root cause:** `audit` dropped `endorsements` from `verify.diff`'s problems, so any number of endorsements passed
  as long as their ids matched the claim. That's how C-0022 (2 where 1 was wanted) passed, and the lab's C-0007
  split and C-0001 bound-twice did too.
- **Change:** when the policy matches the request, the Judge also counts the new endorsements. More than allowed
  gives **UNSURE**: "N new endorsements for one request, expected M".
  - One is allowed. Two are allowed when some of the changes, but not all, needed an answer the policy record can't
    give, the same split as `planner.split_jobs`.
  - The Judge works the allowed number out from the request and the old fields. It runs `fill_from_policy` on a copy
    of the request, then `review_paths`, so a question the record could have answered doesn't count. It never
    trusts Endorse's list of what it asked.
- **Is 2 ever legitimate?** Yes. In the results JSON, "new endorsements: got X, want Y" shows C-0014 and C-0023 want
  2, with the human answer on `license_no` and `dob` respectively. They still PASS. C-0022's original path (a
  question about the last name, which the record settles, then 2 endorsements) is now UNSURE.
- **Tests:**
  - `test_06_two_endorsements_after_a_needless_pause_are_flagged` (C-0022 as it ran)
  - `test_06_two_endorsements_for_a_clear_request_are_flagged` (bound twice)
  - Plain guard: `test_06_a_real_pause_may_split_into_two_endorsements` (C-0014).

## 07 · prompt caching

- **Files:** `agent/models.py`, `agent/writer.py`, `agent/planner.py`, `agent/judge.py`. `baseline.py` is unchanged
  and picks up the system block through `Claude.complete`.
- **Change:**
  - `Claude.ask` sends `system` as one text block with `cache_control: {"type": "ephemeral"}`, so tools + system
    are cached. There's no top-level automatic caching.
  - The Writer sends its user turn as two blocks: `GOAL` with `cache_control` (fixed for every step of a job), then
    `DONE SO FAR` / note / `PAGE` without it.
  - decide moves the static SOP text (about 2.5k tokens) into the system prompt, ahead of anything about the case.
    The user message is the same prompt minus the SOPs.
  - `Call` gains `cache_read` and `cache_write` (from `cache_read_input_tokens` and `cache_creation_input_tokens`).
    `tokens` now counts cached input too.
  - The trace for each model call ends with `(stop_reason …, cache read N, cache write M)`. TraceEvent is frozen,
    so this goes in `output`.
  - `cost_usd` prices cache reads and writes through `intake.extract.cost`, which is fixed and committed on this
    branch. Every cost figure, `trace cost_usd` and the evals' `score.py` totals, goes through `Spend.add`.
- **Does the Writer's tools + system prefix alone reach Sonnet 5.5's 512-token minimum?** Probably, but I couldn't
  verify it.
  - `count_tokens` is free but needs an API key. There's none in the environment, and `.env` is off limits.
  - Estimate: the system prompt is 515 characters and the tools JSON 1,597, which is about 528 tokens at 4
    characters per token, or about 630 if the JSON tokenizes at 3.2 characters per token. The API also adds its own
    tool-use system text, which sits in the same prefix.
  - Either way the GOAL breakpoint (tools + system + GOAL) is well past 512, so steps 2 onward of each job read the
    cache.
  - decide's tools + system + SOPs is about 2.8k tokens and should be read across cases within the 5-minute TTL.
  - The Judge's `all_same` prefix is under 512, so it isn't cached, and there's no surcharge either.
- **Tests:**
  - `test_07_writer_caches_the_system_and_the_goal_and_nothing_else`: exactly two `cache_control` in the whole
    request, and none at the top level
  - `test_07_call_records_cache_tokens_and_prices_them`
  - `test_07_decide_puts_the_static_sops_before_the_case`

---

## 08 · re-check against the original policy (fix-loop round 2)

Round 1 (`results/20261221-202424-47dd63.json`, 01–07 applied) passed 13 of 15. C-0023 failed like this:
- job 1 bound the Highlander replacement
- Endorse paused for the new driver's DOB
- after the answer, `ask()` re-ran `planner.gates` against the policy Endorse had just changed
- that policy has no 2014 Highlander, so Endorse escalated `target_not_found` with a write already on the policy
- the Judge FAILed it

The gates are about the request as sent, so after a pause they now see `plan.before`, the policy as it was before
any write.

- Files: `agent/loop.py` (one line)
- Needs: 01–07 applied first
- Test: `tests/test_agent_round2.py::test_08_a_pause_after_a_bound_job_rechecks_the_original_policy`
- If 01–07 are already applied:

```sh
git apply patches/08-recheck-against-the-original-policy.patch
make test
```

The test is a new file, so applying 08 doesn't touch `tests/test_agent_fixes.py`.

Two other round-1 failures were fixed outside `agent/` on the same branch:
- **C-0023 (eval harness):** the simulated human and the review grader looked fields up by position in truth's
  change list. Intake had listed C-0023's changes in the other order, so the reviewer answered `""` for the DOB.
  `evals/score.py` now matches a path to the same change by type.
- **C-0008 (intake):** an effective date equal to the email's own date gets confidence 1.0 (manual §4.2: the request
  date is always an acceptable default).

## 09 · the Judge doesn't doubt under-16 on an age it can't work out

The headline run (`results/20261221-213300-ad15bd.json`, 01–08 applied) passed 120 of 120. The Judge said UNSURE on
3 of them, all C-0019:
- the new driver is 15 and the email says "asap", so intake has no effective date
- Endorse escalated `driver_under_16`, which is right
- the Judge re-checks that rule by measuring each added driver's age on the effective date. With no date,
  `planner.age_on` returns `None`, and the old check read "no age under 16" as "no driver is under 16"

The Judge now doubts `driver_under_16` only when every driver being added has a known age of 16 or more. A missing
DOB or a missing effective date leaves the escalation alone. Citing the rule with no driver being added is still
doubted.

- Files: `agent/judge.py` (one line, plus a comment)
- Needs: 01–08 applied first (05 added the check)
- Test: `tests/test_agent_round3.py`. 2 cases are xfail until 09 is applied; the 3 plain guards pass before and
  after
- Judge lab: none of its scenarios cites `driver_under_16`, so its numbers don't change
- Verified with `git apply --check` only. Run `make test` after applying it.

```sh
git apply patches/09-judge-under-16-without-a-date.patch
make test
```

---

## Predicted results on the 11 Dec 21 failures

Fixed, if decide proceeds as it did on similar cases: C-0003, C-0006, C-0009, C-0022, C-0023, C-0027, C-0031, C-0034,
C-0035 and C-0039. C-0008 stays open: it now finds the policy but pauses on `effective_date` (intake). Currently
passing cases at risk: C-0018 (see 02). C-0036 keeps escalating, now for the right reason (see 01).

## Follow-ups (not in these patches)

- **VIN check-digit gate (protects C-0018):**
  - In `planner.gates`, a `replace_vehicle` whose `new_vin` is filled in but fails `intake.extract.vin_ok` would
    escalate `vin_not_17_chars` or `vin_check_digit_fails` (both SOP escalate rules), before decide sees it.
  - Of the 40 Dec 21 requests, only C-0018's new VIN fails `vin_ok`, and its truth is that escalation.
- **C-0008's effective date:** done in round 2 (intake, see 08 above).
- **VIN gate:** in round 1, decide itself escalated C-0018 as `vin_check_digit_fails`, so it passed. The gate is
  still the safer place for this check.
- **Street-suffix normalisation in the Judge:** settle "Ln"/"Lane", "Dr"/"Drive" and so on in code before
  `all_same` asks the model. It would have to touch only the last word of the street, because "St" can also mean
  Saint. I left it out because it's easy to get subtly wrong.
- **`sop_combined_no_bill_of_sale`:** its truth file wants 2 endorsements, but `split_jobs` treats any `documents.*`
  path as blocking the whole request, which gives 1. It isn't in the original 40, but the generated set will flag it.
