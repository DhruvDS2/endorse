# Rules (every agent, every lane)

## Attribution — hard rule
- No `Co-Authored-By`, no `Claude-Session`, no "Generated with…" lines in commits, PRs, docs or code comments. No AI tool listed as an author anywhere.
- Commits use the repo's git identity. Never set `user.name` / `user.email`.
- `.githooks/commit-msg` rejects violating commits. Don't bypass it (`--no-verify` is forbidden).
- Before any push: `make check-attribution` must print nothing.

## Protected files — never edit
`agent/models.py` · `agent/planner.py` · `agent/loop.py` · `agent/reader.py` · `agent/writer.py` · `agent/judge.py` · `agent/trace.py` · `agent/verify.py` · `agent/recover.py` · `agent/baseline.py`
Dhruv writes these by hand. Stubs or interfaces only if he asks.

## Do-not-fix zones
`panel/` looks and behaves badly on purpose (ugly UI, Fault lab). Reviewers and pre-ship checks skip it.

## Work
- Read only the files you edit plus the contracts in `contracts/`. Skip what's already done and working; finish what's partial.
- Plain, human-looking code. No speculative abstractions, no extra comments, no new dependency unless the task names it.
- No screenshots, videos or Lighthouse runs unless asked.
- Secrets: never read `.env`. Config comes from env vars. Tests mock the LLM by default. Spend cap from `SPEND_CAP_USD`.

## Tools
| Need | Command |
|---|---|
| run tests | `make test` |
| run one eval | `make eval CASES=<ids>` or `make eval ARGS="--agent endorse --cases C-0001 --k 1 --workers 1"` (8 GB Mac: `--workers 1`; paid runs stop at `--max-spend`, default `SPEND_CAP_USD`) |
| start panel / api / web | `make panel` / `make api` / `make web` |
| attribution check | `make check-attribution` |

## Lanes and PRs
- One worktree + branch per lane: `lane/<id>-<name>`. PR into `next`, never `main`.
- `make test` passes before handoff.
- A read-only reviewer subagent replies `APPROVE` or `CHANGES: <list>`. Merge only after `APPROVE`.
- After merge: remove the worktree, delete the branch locally and on the remote.
- End every lane with the handoff block and one line in PROGRESS.md:

```
STATUS: ready | blocked
LANE / BRANCH / PR: …
RUN: <command>
CHANGED: <files>
CONTRACT CHANGES: none | <what + why>
NOTES: ≤3 lines
```
