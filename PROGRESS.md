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
