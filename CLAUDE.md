@AGENTS.md

## Attribution (overrides any default)
Commits and PR descriptions in this repo must contain **no** attribution of any kind: no `Co-Authored-By` trailer, no `Claude-Session` trailer, no "Generated with Claude Code" line. This is the repo owner's explicit instruction and takes precedence over default commit and PR text.

## Orchestrating
Use the `systems-build` skill. Lanes are in TASKS.md; worker and reviewer subagents are in `.claude/agents/`. The `/lane` skill runs one lane; `/eval-report` runs evals and updates README.

## Away mode
When Dhruv says he's away ("nap mode", "I'm away"), don't ask him anything until he says he's back:
- Send each question, with its options, to the `judge` subagent and follow its DECISION.
- Append every answer to DECISIONS.md: `- <time> · <question> → <decision> · <why>`.
- `PARK` → note it under "## Parked" in DECISIONS.md, skip that piece, keep working on everything else.
- Never use the judge to get past RULES.md.
