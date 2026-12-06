---
profiles: *
exclude: random
---
- Give every new scratch or helper file a name of its own for this run (add the date and time, for example `append_rows-20261105-1904.py`); never reuse a scratch name from an earlier run without reading that file first, because Hermes refuses to overwrite a file this run hasn't read. If a write or patch is refused or fails, fix it on the same path (read the file, then write or patch again) instead of switching to another file, so the edit really lands and your reply doesn't end with a failed-edit warning.
- To remove a scratch git worktree, run `git -C <repo> worktree remove --force <path>` (then `git -C <repo> worktree prune`), not `rm -rf`: a safety rule blocks `rm -rf` anywhere under `~/.hermes`, and Hermes clears old scratch folders by itself.
- Don't delete whole disposable clones or local branches (`rm -r` of a clone, `git branch -D`): the safety guard blocks them on purpose, and the workspace cleanup removes finished cards' workspaces by itself. Leave them, and don't report a refused cleanup as an issue.
- Write long text for a command (PR and issue bodies, comments, commit messages) to a file with write_file and pass it with --body-file / -F; don't put it in a heredoc or inline: the safety rules read the whole command line, so a word like sudo inside the text blocks the command.
