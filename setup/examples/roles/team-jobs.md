# Scheduled jobs for a project team

Create them after the profiles work. Replace every `<...>`. `[SILENT]` as the whole reply posts nothing.

## Auto mode (the team lead)
`automode on <project>` creates the hourly job for the whole team, `automode off <project>` pauses it. The model runs only when
the team's cards changed, or every 4 hours.

## Evening update (the team lead)
First tell `pending-human` which repository and Discord server belong to the team, or pull requests are left out. In
`~/agents/pending-human/config.json`: `{"<project>": ["<org/repo>", "<Discord server id>"]}`. Then:

`hermes -p <project> cron create "0 19 * * *" "$(cat evening-update.txt)" --name "Evening update" --deliver discord:<channel id>`

```text
Post one update for the team, in at most two messages and in words that need no knowledge of the tickets. Check the board, the
issues and the latest QA verdicts fresh; never copy yesterday's lists. Order:
1. One line: the most important thing that changed today.
2. **Built today: <focus>**: what a user can do now that they couldn't do yesterday, one line each, and how far it got (live and
   passed QA, live but not checked, merged but not live). No tests, tooling or CI work. If nothing: "No new features today" and
   what is being worked on. The focus is the first item under "Focus now" in <docs>/roadmap.md.
3. **Left to build: <focus>**: features users can't use yet, in order, one line each: what they will be able to do, the issue
   link, where it stands or who it waits for, and a rough date marked as an estimate.
4. **Done today**: at most 5 lines, only from `day-summary --repo <org/repo> --agent-logins <agents' GitHub login>`.
5. **Waiting on people**, oldest first, from `pending-human`: who, what is needed, how long, link. Tag each person once.
Counts come from those commands, never from your own tally. If one fails, say the list is unavailable.
```

## Weekly lean review (the architect)
`hermes -p <project>-architect cron create "0 10 * * 1" "<text>" --name "lean review" --deliver discord:<channel id>`

```text
Weekly lean review (shared rule 89). Run `bloat-report --repo <checkout> --product <app folder> --docs docs`, and look at last
week's CI minutes and the cards with the most runs (`bloat-report --board`). Fix the top 1 to 3 wins by deleting or simplifying,
never by adding process. Reply with three lines (found, changed, next), or exactly [SILENT] when nothing is over budget.
```

## Weekly drift report (the architect)
Uses the kit's `drift-report` skill: `hermes -p <project>-architect cron create "0 11 * * 0" "<text>" --skill drift-report --name "drift report" --deliver discord:<channel id>`

```text
Weekly drift check; nobody is watching. Run `quota-status --gate` first; if it says paused, reply exactly [SILENT]. Use the
drift-report skill on <checkout>, the default branch in a temporary worktree. Write the report to <docs>/drift/. No drift: one
line. Drift: a short summary and one card, for yourself when the documents are out of date, for <project>-dev when the code
misses a contract. Never edit or push anything during the check.
```

## Machine crontab (`crontab -e`)
Shared rules rely on these: rule 53 on `pr-model`, rule 59 on the estimates, rule 15 on the cleanup.

```cron
PATH=/home/<user>/.local/bin:/usr/bin:/bin
*/10 * * * * coding-run reap            # wakes cards whose coding run died
*/10 * * * * pr-model <org/repo>        # writes "Built by: <model>" into pull requests
15 6 * * * kanban-stats --repo <org/repo>   # writes ~/agents/estimation.md
15 */6 * * * python3 $HOME/agents/src/workspace-clean/workspace-clean.py   # removes old card workspaces and builds
20 4-9 * * * $HOME/agents/src/maintenance/cli-update   # updates Claude Code and Codex when no run is active
```
For the cleanup, first: `mkdir -p ~/agents/src/workspace-clean && cp ~/agents/src/maintenance/workspace-clean* ~/agents/src/workspace-clean/`.
See what it would remove with `python3 ~/agents/src/workspace-clean/workspace-clean.py --dry-run`.
