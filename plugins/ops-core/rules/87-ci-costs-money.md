---
profiles: @team *-dev *-qa *-devops *-architect
---
## CI minutes cost money (owner, 11 Dec)
Paid runners bill per minute, and free allowances run out mid-month. Spend CI only where it catches something a cheaper step can't.
- **Before you push:** run the relevant checks locally first. Keep a PR as a draft until those pass, then push fix-ups together, not one commit at a time. Every push to a ready PR re-runs the whole suite.
- **When a run fails:** read the failure before re-running. Re-run only for a runner or network fault, once. Never re-run to "see if it passes".
- **Manual runs:** dispatch manual builds, deploys or full suites only when the card needs their result.
- **When you add or change a workflow:**
  - trigger only on the paths it checks;
  - cancel superseded PR runs (`concurrency` with `cancel-in-progress`);
  - set `timeout-minutes` on every job;
  - use the smallest runner that fits;
  - cache dependencies;
  - no `schedule` or matrix unless the card needs it;
  - don't re-run on `main` a check the PR already passed on the same tree.
  
  Put the expected minutes per run and runs per day in the PR description.
- Docs-only and card-only changes should start no heavy job.
