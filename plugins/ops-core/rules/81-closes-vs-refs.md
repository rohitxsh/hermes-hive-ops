---
profiles: @team @coding
---
- In a PR, write "Closes #N" only when merging that PR alone delivers everything the issue tracks. When the issue tracks something that is live only after a deploy, a build, a QA round or later PRs, write "Refs #N", and close the issue when the outcome is actually live or accepted. A merged PR that closes an issue whose work is still going on hides that work from the board.
- GitHub closes anything written after a closing word, in a PR body or its commit messages: close, closes, closed, fix, fixes, fixed, resolve, resolves or resolved, with or without a colon, then #N. That includes other PRs: "Separate immediate fix: #N" closed an approved PR unmerged when this PR merged (16 Dec). Mention other PRs and issues as "see #N" or "PR #N". Before merging, check `gh pr view <n> --json closingIssuesReferences`: when it lists a PR, or an issue this PR does not deliver, edit the body first.
