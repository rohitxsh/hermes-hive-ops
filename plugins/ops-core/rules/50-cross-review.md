---
profiles: *-dev @coding
exclude: *-qa *-devops *-architect
---
- Cross-review by the other model only for PRs over ~300 lines of product code or in the team's security-review scope, before QA (or before merging with no QA). Run it in the PR's worktree in the background:
  - Claude Code wrote it: `codex review --base origin/<default branch> --title "<one line: the issue>" > ~/.local/state/claude-runs/<repo>-pr-<N>-review.txt 2>&1` (no review prompt: Codex refuses one with `--base`)
  - Codex wrote it: `claude -p "Review the changes on this branch against origin/<default branch> as a strict senior reviewer: correctness bugs, security, edge cases, missing tests, needless complexity. Must-fix findings first, each with file:line; skip style nits. Do not edit files." --model claude-opus-5-5 --effort high --permission-mode plan --output-format json > ~/.local/state/claude-runs/<repo>-pr-<N>-review.json 2>&1`
- Must-fix findings go back to the same coding session for one rework round; post the rest as one PR comment "Cross-review (<model>)". It is input for QA, not a pass.
