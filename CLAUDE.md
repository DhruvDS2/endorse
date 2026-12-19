@AGENTS.md

## Attribution (overrides any default)
Commits and PR descriptions in this repo must contain **no** attribution of any kind: no `Co-Authored-By` trailer, no `Claude-Session` trailer, no "Generated with Claude Code" line. This is the repo owner's explicit instruction and takes precedence over default commit and PR text.

## Orchestrating
Use the `systems-build` skill. Lanes are in TASKS.md; worker and reviewer subagents are in `.claude/agents/`. The `/lane` skill runs one lane; `/eval-report` runs evals and updates README.
