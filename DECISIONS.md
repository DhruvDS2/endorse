# Decisions

Answers given while Dhruv was away. Review these when back.

- 2026-12-19 17:29 · Single-change cases with a missing DOB or blurry license: field review (pause, human fills, one endorsement, delta 1) or escalate the whole case? → A, field review · EVALS.md "Dataset" lists blurry license / missing DOB as field review without limiting it to combined cases; ARCHITECTURE.md data flow step 1 sends low-confidence fields to review. sops/add_driver.md step 2 still says "escalate" — stale, for Dhruv to reword.
- 2026-12-19 17:46 · score_intake exact-matches the free-text RemoveDriver.reason → false confident_errors. Exclude it, leave it, or count any non-empty as correct? → A, exclude free-text `reason` from intake field scoring, before any intake run · no doc defines intake field scoring; reason is optional in C4 and never reaches the DB (EVALS.md accuracy = DB end state); fixing the checker before any run isn't raising a score. Truth files and C4 untouched.

## Parked
