# Decisions

Answers given while Dhruv was away. Review these when back.

- 2026-12-19 17:29 · Single-change cases with a missing DOB or blurry license: field review (pause, human fills, one endorsement, delta 1) or escalate the whole case? → A, field review · EVALS.md "Dataset" lists blurry license / missing DOB as field review without limiting it to combined cases; ARCHITECTURE.md data flow step 1 sends low-confidence fields to review. sops/add_driver.md step 2 still says "escalate" — stale, for Dhruv to reword.
- 2026-12-19 17:46 · score_intake exact-matches the free-text RemoveDriver.reason → false confident_errors. Exclude it, leave it, or count any non-empty as correct? → A, exclude free-text `reason` from intake field scoring, before any intake run · no doc defines intake field scoring; reason is optional in C4 and never reaches the DB (EVALS.md accuracy = DB end state); fixing the checker before any run isn't raising a score. Truth files and C4 untouched.

## Calls made while building (Dhruv present, Dec 20)
- `agent/models.py` uses tool_choice "auto" plus "call exactly one tool" and one nudge: newer models reject a forced tool_choice (400). Dhruv approved this one edit to a protected file.
- Evals run with `--workers 1` on the 8 GB Mac; four browsers plus the servers ran out of memory.
- The run-wide spend cap stops starting runs and lets in-flight runs finish, so it can overshoot by up to one batch of `--workers` runs.
- Row grow: the content rise ends 350ms after the click (110ms delay + 240ms). Accepted: each single animation is ≤ 300ms.
- Row grow: the white sheet exists only while moving; once landed the case view is the approved mock exactly. To match the mock, the breadcrumb's "Inbox" became the Back button.
- Case tabs: Email is the default tab (the mock has no tabs). Stat cards stay above the tabs. The Timeline modal's step stagger went from 50ms to 40ms to match the tab spec.
- The doc edits to ARCHITECTURE.md, TASKS.md and agent/README.md were mangled by a markdown editor (autolinked `PLUS.md`, `&gt;`, broken tables). They were restored from git and re-applied as plain text.

## Parked
- 2026-12-19 17:55 · Live intake run on all 40 cases (`python -m intake`, then `python -m evals.intake_report <dir> --split dev`) for L4's "accuracy reported". It calls the API with Dhruv's key and spends money (well under the $5 SPEND_CAP_USD). judge.md says park anything about his keys or money, so it waits for Dhruv. A dry run over all 40 cases works end to end at $0.
  → Resolved: Dhruv approved on return; dev run done ($0.22, see PROGRESS.md).
