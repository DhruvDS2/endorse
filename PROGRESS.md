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
