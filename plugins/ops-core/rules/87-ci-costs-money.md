---
profiles: @team @coding
---
## CI minutes cost money (owner, 11 Dec)
Paid runners bill per minute, and free allowances run out mid-month. Spend CI only where it catches something a cheaper step can't.
- **Before you push:** run the relevant checks locally first. Keep the PR a draft while you work and through QA rounds; QA marks it ready when it passes (review-rounds rule), which starts the full suite once. Push fix-ups together, not one commit at a time: every push to a ready PR re-runs the whole suite.
- **Paid minutes for normal PR checks are pre-approved** (owner, 19 Dec): this rule cuts waste, it never blocks work. Never park a card, hold a PR or ask anyone for a free or no-cost runner; when a self-hosted runner is offline or busy, the normal checks run on the next runner in the order.
- **When a run fails:** read the failure before re-running. Re-run only for a runner or network fault, once. Never re-run to "see if it passes".
- **Manual runs:** dispatch manual builds, deploys or full suites only when the card needs their result. Never dispatch PR checks by hand (`workflow_dispatch`) to test a draft: run them locally.
- **When you add or change a workflow:**
  - trigger only on the paths it checks;
  - skip heavy jobs on draft PRs (`if: github.event.pull_request.draft == false`, with `ready_for_review` in the `pull_request` types);
  - cancel superseded PR runs (`concurrency` with `cancel-in-progress`);
  - set `timeout-minutes` on every job;
  - use the smallest runner that fits;
  - cache dependencies;
  - no `schedule` or matrix unless the card needs it;
  - don't re-run on `main` a check the PR already passed on the same tree.
  
  Put the expected minutes per run and runs per day in the PR description.
- Docs-only and card-only changes should start no heavy job.
