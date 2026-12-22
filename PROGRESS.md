# Progress

| Date | Lane | Status | PR | Note |
|---|---|---|---|---|
| 2026-12-19 | planning | done | – | docs, contracts, SOP drafts, case view mock approved |
| 2026-12-19 | W0 skeleton | ready | #1 | panel + C-0001 + scripted agent + scorer; eval accuracy 1/1, duplicates 0; make test 5 passed in ~2s |
| 2026-12-19 | W1 interfaces | done | #2 | fault hook stubs wired into panel; truth gains expected_effective_date / expected_changes / expected_review_fields; combined-request policy |
| 2026-12-19 | L4 intake | done | #3 | email + PNGs → ChangeRequest, code-checked confidence, spend cap, dry-run; score_intake + intake_report; LLM mocked in tests |
| 2026-12-19 | L1 PolicyDesk | done | #4 | all tabs, staged endorsements (address, add/remove driver, replace vehicle, combined), relative re-rating in rating.py |
| 2026-12-19 | L2 Fault lab | done | #5 | slow, popup, timeout, false_fail, stale; per case from meta.json; /faultlab UI |
| 2026-12-19 | L3 data | done | #6 | 60 seed policies (5 states), 40 cases, 9 license PNGs, truth checked case by case; 7 rule-blocked, 4 field review, 1 no-op |
| 2026-12-19 | W1 scorer fix | done | #7 | free-text remove reason not scored in intake. Suite on next: 260 passed in ~8s; C-0001 accuracy 1/1, duplicates 0. Live intake run parked (paid) |
| 2026-12-19 | L5 prep | done | #8 | C7 agent entrypoint contract; intake CLI loads .env |
| 2026-12-19 | intake live run (dev) | reported | – | 20 dev cases, claude-sonnet-5-5: field accuracy 147/156, confident errors 0, review recall 2/2, $0.22 total. 12/20 cases flagged for review vs 2 expected (5 correct-but-low-confidence, 6 old vehicle given by year/make/model, which C4 can't express) |
| 2026-12-19 | L5 eval runner + scorer | done | #9 | --agent/--model/--faults/--split/--workers/--compare, fresh DB + panel per run, child-process timeouts, every EVALS.md metric, results/*.json + .md. Scripted C-0001 × 5 faults: none pass, false_fail accurate but not completed, slow/popup/timeout fail (no recovery; scripted has a 10s click timeout). Suite 284 passed |
| 2026-12-19 | C4 old vehicle | done | #11 | ReplaceVehicle gains old_year/old_make/old_model (Dhruv approved); 10 replace truth files re-read against emails; intake report adds needless flags + cases sent to review. Year stays required (Dhruv) |
| 2026-12-19 | L6a API + case view | done | #10, #12 | FastAPI :8002 + React/Vite shell, Inbox list, case view per approved mock, ledger + timeline modal, approve/fix/reject stored. #12 restored test fixtures that an unanchored .gitignore hid |
| 2026-12-19 | eval snapshots | done | #13 | results rows carry policy_before/policy_after for the case view. Suite 300 passed |
| 2026-12-19 | intake live run 2 (dev) | reported | – | after C4: field accuracy 172/174, confident errors 0, review recall 2/2, cases sent to review 10/20 (expected 2), $0.22. 6 of the 8 needless reviews are correct values the model rates 0.6–0.8 |
| 2026-12-19 | L6a timeline fix | done | #14 | case timeline always starts with the intake step; list/detail status agree |
| 2026-12-19 | L6b prep + pages | done | #15, #16, #17, #27, #28 | route/page stubs; Review queue + Traces; Overview + Inbox + nav pill/content motion; Evals + SOPs + Fault lab (paid runs need confirm_paid); sidebar fixed at 375px |
| 2026-12-19 | W3 step 0 | done | – | contracts C1/C4/C8, expected_outcome, docs, RESEARCH.md; later: seed endorsements, C4 approval_code + documents, C5 rules field |
| 2026-12-19 | W3-F save as test | done | #18 | reviewer fix/approve/reject → data/cases/reg_* with truth |
| 2026-12-19 | W3-A PolicyDesk realism | done | #19 | Start Policy Change → Quote (prorated) → Bind & Issue; 30-day window, UW approval codes, UW referral (> $80k, driver < 18), bill of sale, out-of-sequence + Resolve, PANEL_TODAY |
| 2026-12-19 | W3-D graders + metrics | done | #20, #24 | 7 graders, pass@1, pass^k, --k --set --models, PANEL_TODAY per case; #24 made run tests ignore a local WORKER_MODEL |
| 2026-12-19 | W3-B false_success | done | #22 | Bind shows success, writes nothing; per case + Fault lab |
| 2026-12-19 | W3-C cases | done | #23 | 17 new cases (57); bill of sale on 10 originals; C-0020/21/36 → escalate_rule, C-0029 → pending_uw |
| 2026-12-19 | W3-E SOP → tests | done | #21 | YAML rules in 5 SOPs (51 rules) → 56 generated sop_* cases; `make sop-tests` idempotent |
| 2026-12-19 | W3-G intake new types | done | #25 | suffix, mailing address, name correction, approval code, bill-of-sale documents |
| 2026-12-19 | W3-H manual + retrieval | done | #26 | 16k-word servicing manual, 6 overrides; SQLite BM25 + bge-small hybrid retrieve(); 6 buried-rule cases (63 total); cited_correct_rule grader; recall@3 6/6 but reviewer judges it easy (state name + a hard-coded value band in queries, BM25 alone also 6/6) |
| 2026-12-19 | Wave 3 done | ready | – | make test 869 passed; `make eval ARGS="--set original --k 1"` runs all 40 end to end (scripted: 1/40, others "no scripted request"); check-attribution empty |
| 2026-12-20 | agent first runs | reported | – | Dhruv's agent/ (models, loop, verify, recover, planner, baseline). models.py switched to tool_choice auto + one nudge (Dhruv-approved one-time edit). C-0001 + C-0007 × 6 faults, k=1: 12/12 pass, 0 duplicates, 0 wrong-policy writes; $0.05–0.15 and 32–67s per run |
| 2026-12-20 | intake fixes | done | #29, #30 | add/remove driver names no longer land in name-correction fields; notes are facts only; a stated relationship mapped to "other" isn't rated uncertain. Dev intake (32 cases, before #30): 278/281 fields, 0 confident errors, review recall 3/3 |
| 2026-12-20 | agent v1 | done | #31 | Dhruv's models, planner, loop, verify, recover, baseline committed. Reviewer integrity check: nothing in agent/ reads truth or the panel DB; the password never reaches traces |
| 2026-12-20 | agent v1 rerun, one worker | reported | – | 8 GB Mac ran out of memory at 4 workers, so `--workers 1`. Sonnet 5.5, C-0001 + C-0007: no faults 2/2, six faults 12/12, 0 duplicates, 0 wrong-policy writes, $1.13 total, 25–54s per run (slowest under timeout and false_success) |
| 2026-12-20 | eval spend cap | done | #32 | `--max-spend` (default SPEND_CAP_USD) caps the whole run, not just each process: no new runs once intake + run cost reaches it, recorded in results; exit 1 |
| 2026-12-20 | UI row grow | done | #33 | Inbox row grows into the case view (260ms), Back / Esc reverse into the row, focus follows; landed page matches the mock to 0px; deep links fade; reduced motion off |
| 2026-12-20 | UI case tabs | done | #34 | Email · Request · Agent run · Policy tabs, lime pill 280ms, arrow / Home / End keys, panel rise 240ms, no exit animation; every mock section kept; no sideways scroll at 375px |
| 2026-12-20 | agent v1+ + docs | done | this PR | Dhruv's v1+ split: Endorse (loop.py) grades the Writer; Reader, Writer, Judge, trace added (V1_PLUS.md). Imports, C7 signature, tool_choice auto and baseline imports checked; make test 870 passed. No live run yet. All docs updated; editor-mangled docs restored |
| 2026-12-21 | W5-J Judge lab | ready | this PR | `make judge-lab`: 41 planted outcomes on 13 cases, fake LLM, no spend. Current Judge flags 19/27 defects (all FAIL); misses split/double-bound endorsements, escalations with no rule or a false target_not_found, and a false "no change". False alarms 4/14: 3 formatting controls the fake settles, 1 real (correct C-0006 replace FAILed: no old year) |
| 2026-12-21 | W5-P Endorse patches | ready | this PR | patches/01–07 for agent/ (Dhruv applies) + 55 tests, xfail until applied; all applied: make test 942 passed. Judge lab with all applied: catch rate 27/27 (was 19/27), false alarms 3/14 (formatting controls only). Predicted 10/11 Dec 21 failures fixed; C-0008 still pauses on effective_date (intake 0.8), C-0018 likely regresses after 02 (needs a VIN check-digit gate). Intake cost now prices cache reads/writes |
| 2026-12-21 | W5-R2 Fix-loop round 2 | ready | this PR | Round 1 with 01–07: 13/15 for $0.44, cache hits confirmed. patches/08 (agent/loop.py, Dhruv applies): after a pause the gates see the policy as it was before any write (C-0023). evals/score.py matches review paths to truth by change, not position (C-0023's reviewer answered ""). Intake: the email's own date as effective date is confidence 1.0, manual §4.2 (C-0008) |
| 2026-12-21 | W5-F Small fixes | ready | this PR | patches/09 (agent/judge.py, Dhruv applies): the Judge doubts driver_under_16 only when every added driver's age is known and 16+, so C-0019's missing effective date no longer makes it UNSURE; 2 tests xfail until applied. Case view: the review card, Paused pills and fix inputs show only while the case waits on a person (a finished C-0023 run asked for a DOB it already had). Row grow: the open fade and lift hold only their start, so the timeline popup is no longer trapped inside the case body. make test 949 passed |
| 2026-12-21 | W6-H Hard case set | ready | this PR | 20 `hard_*` cases (ambiguity 3, conflict 3, messy 5, rules 4, out_of_scope 2, safety 1, panel 2), `--set hard`, category in meta.json. Outcomes: verified 10, escalate_rule 7, review_field 2, pending_uw 1. Panel faults `renamed_bind`, `paged_drivers` (off by default, default HTML byte-identical); the runner adds a case's meta faults to the condition. 3 seed policies appended, first 63 byte-identical, sop_* regenerate unchanged. An ideal run through the panel passes all 20. make test 1057 passed (after merging next). Not merged: waits for the blind truth check |
| 2026-12-22 | W6-R README results | ready | this PR | Blind truth check of the 20 hard cases: a second agent re-derived every outcome from the email, policy and docs only and agreed on all 20 (second readings noted for hard_01, 04, 16, 18). Hard set k=1: Endorse 10/20, baseline 10/20 (Endorse bound a should-escalate change in 3 cases, baseline 5); spend $1.70, total $10.85 of $20. README: How it works rebuilt around Endorse (boss, code) + Reader and Writer sub-agents + independent Judge; results for the original 40, hard set, faults and Judge lab, with sample sizes, limits and every run |
| 2026-12-22 | W6-T Change titles | ready | this PR | The case list and review queue crashed (500, KeyError) on any run with a mailing-address or name-correction change, first seen on the hard set. Both types get titles in the API and the case view, unknown types fall back to their name, and a test checks every contract change type has a title. make test 1060 passed (patch 09 applied) |
| 2026-12-22 | W6-Z README final | ready | this PR | README cut to what a reader needs: the agent's structure (boss + Reader and Writer sub-agents + Judge), one results table (original 40, hard set, fault lab, side effects, cost), the hard-set failure causes, limits, run and repo map. Run-by-run history stays in PROGRESS.md and results/. Project marked done |
| 2026-12-22 | W7 Scale plan | planned | this PR | Wave 7 in TASKS.md: Phase A, hard-set fixes as patches plus a new held-out hard2 set and a re-measure; Phase B, the remaining case sets, a model sweep, a regression gate, cost controls; Phase C, a live runner, email ingest, concurrency with per-policy locks and persisted idempotency, durable state, an ops view; Phase D, a terminal UI and vision; plus housekeeping. Nothing started |
| 2026-12-22 | W7 plans-future.md | ready | this PR | plans-future.md: where v1 stands, the Wave 7 scale plan (same lanes as TASKS.md) and the open items (the portfolio write-up drafts, the explainer page), for when the project is picked up again |

## Ideas to expand

Everything raised while building, roughly in the order it would pay off. Nothing here is started.

### Prove what's built
- **First live v1+ run:** C-0001 + C-0007 × 6 faults, k=1, `--workers 1` (about $1.13, as for v1). Then the 32 dev cases at fault `none` to size cost before anything bigger.
- **Full eval per EVALS.md:** baseline + Endorse on Sonnet 5.5, 63 cases × 6 faults × k=3, plus Haiku and Opus on the original 40. About $150–200 and hours; `--max-spend` now stops it at the cap. Then `/eval-report` fills the README results table (still "–").
- **Baseline vs Endorse headline:** the comparison that matters is duplicates and wrong writes under false_fail / false_success. Run the baseline on the same 2 cases × 6 faults first (cheap) to see the gap.
- **v1+ metrics:** Writer first-try accuracy, Endorse catches, Judge catches, Judge false alarms (EVALS.md).

### Agent (Dhruv's files)
- `agent/planner.py:172`: `max_tokens=600` is the likely cause of a one-off "model gave no decision". Raise it.
- The planner passes `state` but not `today` to `rules.retrieve()`, so date-bound manual sections can't be ranked by date.
- The decide event's `reason` can come back empty. Require one sentence.
- Rewrite the 5 SOPs in your own words. `sops/add_driver.md` step 2 still says "escalate" where field review is the decided behaviour (DECISIONS.md).
- LLM explanation after a mismatch: plain words for the reviewer on what went wrong. It explains, never approves; the diff stays code.

### Intake
- **Two readers for images:** cross-check the license number / VIN / bill of sale with a second reader. Tesseract is free and local (needs `brew install tesseract` + `pytesseract`); a second vision call costs about $0.01 per case with no install. Agree → confident; disagree → human review. Targets both needless reviews and confident misreads on blurry photos.
- **Needless reviews:** dev intake sends 13/32 cases to review against 3 expected (16 needless field flags). Most are correct values the model rates 0.6–0.8 (relation, old vehicle VIN / make). The two-reader check and per-field calibration would cut these.

### Retrieval
- recall@3 is 6/6 but easy: queries include the state name and a hard-coded value band, and BM25 alone also gets 6/6. Add paraphrased queries without the state, distractor sections and near-duplicate rules, then report BM25 vs hybrid separately.

### Wave 4 (V1_PLUS.md)
- **A. PolicyDesk Terminal:** canvas-drawn 80×24 green screen, F-key flow, same DB and rules (mock first).
- **B. Vision eyes:** screenshot → computer-use tool → click / type / key; Reader and Writer can use either eyes.
- **C. Vision read-back:** read the screen into fields twice, trust only if both agree; the Judge keeps its code diff.
- **D. Evals:** `--mode text|vision --system web|terminal`; accuracy, duplicates, $/case and time per mode, plus the v1+ catch rates.

### Dashboard
- L7 pre-ship: the 5 preship-* agents per TASKS.md (design, states, mobile, real user, launch).
- Policies and Settings pages (v2, no mock yet).
- The README demo GIF is still "todo".
- The tab spec asked for agent-run steps to stagger 40ms. On a tab switch the ledger rows rise together with the panel (`app.css:168`); only the timeline modal staggers. Add a per-row delay if the stagger is wanted.
- `scrollbar-gutter` on the inbox and case view is unproven with classic (non-overlay) scrollbars; check on a mouse-and-scrollbar setup.

### Repo and tooling
- Add deny rules for `agent/reader.py`, `writer.py`, `judge.py` and `trace.py` to `.claude/settings.json`, like the other six protected files.
- `make check-attribution` always exits 0; make it fail when it prints anything so it can't be misread as clean.
- `--max-spend`'s default needs `.env` loaded, which happens only via `python -m evals.run`; a caller of `main()` falls back to $5.
- Merge `next` → `main` once Dhruv approves.
