# Models and quota: keeping agents working inside your plans

Agents run all day, so sooner or later a plan runs out. This page sets up what happens then: which model answers next, when
scheduled work pauses, how it starts again, and how you see it coming. The rules live in `tools/quota/`.

## 1. Choose a chain of providers

Each profile has one main model and an ordered list of fallbacks in its `config.yaml`. Two subscriptions from different
companies make the best first two: their limits reset at different times.

```yaml
model: {provider: <first provider>, default: <model>}
fallback_providers:
  - {provider: <second provider>, model: <model of the same class>}
```

- Pick fallbacks of the same strength. A weak model doing real work costs more to clean up than a pause of a few hours.
- Use one model class per kind of work, not per mood: the strongest for coding and review, a cheaper one for summaries
  and compaction.
- Sign each provider in yourself, once per machine.

## 2. What the quota guard does

It runs every 5 minutes without a model. Scheduled jobs and Kanban work may use the first two providers of a chain. When work
would fall to the third, it pauses, and starts again by itself when a limit resets. Chats with you keep working for as long as
any provider answers. Shortly before a pause, running work is told to finish its step and save a handoff.

Set the limits for the machine in `~/agents/quota-caps.json`:

```json
{"five_hour": 95, "weekly": 95, "all_modes": true, "wrap_margin": 3, "max_coding_runs": 3}
```

| Key | Meaning |
|---|---|
| `five_hour`, `weekly` | Percent of a plan's window at which scheduled work stops, so something is left for you |
| `all_modes` | Apply these limits always, not only in auto mode |
| `wrap_margin` | How many points before the limit the "finish your step" notice comes |
| `track` | Watch only these providers, for example `["claude"]`; others run until they refuse |
| `max_coding_runs` | Coding runs at the same time. More than your CPU and memory can test only creates a queue |

## 3. Optional: pay-per-use keys when both plans are out

Only do this if a pause costs you more than the bill.

1. Set a hard monthly limit on the key at the provider first.
2. Seal the key and name it in `~/.config/hermes-sealed-env.conf` (examples in
   [`hermes-sealed-env.conf`](../setup/examples/hermes-sealed-env.conf)), then add the provider at the end of
   `fallback_providers` with its `key_env`.
3. Allow it per profile: `{"paid_api_fallback": true}` in that profile's home, `quota-caps.json`.
4. For Codex coding runs: `"codex_api_fallback": true` in `~/agents/quota-caps.json`.

Agents should never buy credits or raise a limit. That stays with you.

## 4. See it

- `quota-status` on the machine, or the word `quota` in any agent's chat: usage and reset times, no model needed.
- `pause` and `resume` in a chat stop and restart the background work of that agent's team; in the admin's channel, of all.
- Usage in chat every few hours:
  ```bash
  printf '#!/bin/sh\nexec python3 "$HOME/agents/src/quota/usage-report"\n' > ~/.hermes/scripts/usage-report.sh
  chmod 755 ~/.hermes/scripts/usage-report.sh
  hermes cron create "0 */3 * * *" --name "account usage" --deliver discord:<channel id> --script usage-report.sh --no-agent
  ```
  GitHub Actions minutes can be added to it; the options are at the top of the script.
- `token-stats --days 7` and `efficiency` show which agent, card or job used the most.

## 5. New model versions

`tools/maintenance/cli-update` keeps the coding CLIs current from cron. `model-follow.py` moves every profile to the newest
version of the model families you already use, after checking that it answers. Run it with `--dry-run` first. If you would rather
decide yourself, leave it out and change the model in each `config.yaml`.

## What we learned

- Most waste is agents starting, reading everything and finding nothing to do. Let scheduled jobs check for changes with a
  script first (`--monitor-script`) and start a model only when something changed.
- Rules cost tokens in every turn. Trim them every month.
- After a reset, don't start everything at once: `max_coding_runs` spreads it out.
- Agents should pause quietly. One notice per pause is enough.
