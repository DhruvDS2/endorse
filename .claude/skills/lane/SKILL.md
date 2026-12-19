---
name: lane
description: Run one lane from TASKS.md end to end — worktree, build, test, PR, review, merge, clean up.
---
1. `git worktree add ../endorse-<lane> -b lane/<id>-<name> next`
2. Hand the lane to the subagent TASKS.md names (lane-sonnet / lane-opus / lane-haiku), with the lane row and the contracts it touches written into the prompt.
3. Subagent builds, runs `make test`, commits (no AI attribution), pushes, opens a PR into `next`.
4. Run the `reviewer` subagent on the PR. `CHANGES` → back to step 3 once; still failing → retry the lane on Opus.
5. `APPROVE` → merge, then `git worktree remove ../endorse-<lane>` and delete the branch locally and on the remote.
6. Print the handoff block. Add one line to PROGRESS.md.
