---
profiles: *-dev @coding
exclude: *-qa *-devops *-architect
---
- Cross-review by the other model only for PRs over ~300 lines of product code or in the team's security-review scope, before QA (or before merging with no QA). After rule 53's quota check run it as `coding-run exec <repo>-pr-<N>-review --cwd <PR worktree> -- <command>` (rule 15 for waiting or parking), then read `~/.local/state/claude-runs/<repo>-pr-<N>-review.log`:
  - Claude Code wrote it: `codex review --base origin/<default branch> --title "<one line: the issue>"` (no review prompt: Codex refuses one with `--base`)
  - Codex wrote it: `claude -p "Review the changes on this branch against origin/<default branch> as a strict senior reviewer: correctness bugs, security, edge cases, missing tests, needless complexity. Must-fix findings first, each with file:line; skip style nits. Do not edit files." --model claude-opus-5-6 --effort high --permission-mode plan --output-format json`
- Must-fix findings go back to the same coding session for one rework round; post the rest as one PR comment "Cross-review (<model>)". It is input for QA, not a pass.
