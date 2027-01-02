# hermes-hive-ops

<img src="docs/social-preview.png" alt="hermes-hive-ops: an always-on team of Hermes Agent agents" width="100%">

[![checks](https://github.com/rohitxsh/hermes-hive-ops/actions/workflows/checks.yml/badge.svg)](https://github.com/rohitxsh/hermes-hive-ops/actions/workflows/checks.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Hermes Agent v1.1.2](https://img.shields.io/badge/Hermes%20Agent-v1.1.2-6f42c1.svg)](https://github.com/NousResearch/hermes-agent)

**An opinionated operations kit for [Hermes Agent](https://github.com/NousResearch/hermes-agent).** It turns a vanilla
Hermes install into an always-on team of agents on a small Linux VM: several profiles behind one gateway (Discord),
Kanban that repairs its own stuck cards, shared agent rules kept in one place (the `ops-core` plugin), scheduled
maintenance, safer approvals, memory that learns, and fixes for problems hit in daily use.
It is one way of running Hermes, not the only one, and it is not affiliated with Nous Research.

**Status.** In daily use. Tested on Hermes Agent **v1.1.2** and Linux (an apt-based distribution with systemd).
Patches target that release: after a Hermes update, each patch's `--check` and the daily self-check tell you which
still apply. Take the parts you need; nothing here depends on running all of it.

**Requirements.** Linux with systemd; Hermes Agent v1.1.2 installed in `~/.hermes`; Python 3.12+ and git;
`sudo` for the optional services and for sealing secrets with `systemd-creds`. Discord is the chat surface the gateway
patches and rules assume; the Kanban, quota and maintenance tools work without it.

**Contents:** [Quick start](#quick-start-from-a-vanilla-hermes-install) ·
[Manual steps](#manual-steps-the-installer-cant-do-for-you) ·
[The admin assistant and other agents](#the-admin-assistant-and-the-other-agents) · [What's inside](#whats-inside) ·
[Third-party pieces](#third-party-pieces-installed-by-setupthird-partyinstallsh-not-copied-here) ·
[Conventions](#conventions) · [Checks](#checks) · [Contributing and security](#contributing-and-security) ·
[License](#license)

## Quick start (from a vanilla Hermes install)

```bash
git clone https://github.com/rohitxsh/hermes-hive-ops && cd hermes-hive-ops
cp setup/settings.env.example setup/settings.env      # fill it in (nothing secret)
setup/install.sh --dry-run                            # see what it would do
setup/install.sh                                      # bin tools plugins patches skills third-party config soul health jobs brain
sudo setup/services/install-services.sh "$USER" hermes   # optional: run the gateway as a systemd service; library-update restarts (needrestart) then wait for idle
setup/devtools/install-devtools.sh claude codex gh rtk context7 presentations android-test k6 deno   # optional: coding CLIs (+ RTK, Context7), Marp, Android test phone + Maestro, k6, Deno (Supabase Edge Function tests)
hermes-restart-idle                                   # restart the gateway when no turn is running
sudo systemd-run --unit hermes-reboot-idle --collect ~/.local/bin/hermes-restart-idle --reboot   # after a kernel oops: reboot the VM once idle (also waits for detached coding runs)
```

Every step is idempotent and keeps a backup of what it changes (`*.bak-kit`). Run a single step with
`--steps patches,config`. After every `hermes update`, run `setup/install.sh --steps patches` (the daily self-check
tells you when an update dropped a patch). Since v0.22.6 the built-in browser tools are gone from core: Camofox is the
catalog plugin `camofox` (Hermes adds it only to homes it migrates, so `--steps third-party` installs it in every profile and the overlay turns off `browser_exec`), and a home that had `browser.backend: off`
needs `agent.disabled_toolsets: [browser]` to stay browser-free. An update or a plugin install can re-sync Hermes's venv
and drop the document libraries; `setup/install.sh --steps third-party` puts them back (the self-check reports it). `hermes plugins update` re-syncs the venv the same way, so check the libraries after it too. uv's
`exclude-newer` cutoff can refuse a library version newer than the Hermes release; reinstall with
`--exclude-newer "$(date -u +%Y-%m-%dT%H:%M:%SZ)"`. A `.patch` file that adds a new file leaves it behind as untracked
when you reset the tree for an update; move it aside before `git apply`, or the patch is refused.
Before changing the kit, run `setup/test-vanilla.sh`: it installs the kit twice into a throwaway home holding
vanilla Hermes and checks patches, tools, jobs and the self-check, without touching your real `~/.hermes`.

## Manual steps the installer can't do for you

- **Secrets.** Nothing secret lives in files. Seal each one with systemd-creds, typing the value yourself:
  `read -rsp 'value: ' T && printf %s "$T" | sudo systemd-creds encrypt --name=<name> - /etc/credstore.encrypted/<name>; unset T`.
  Services read them through `LoadCredentialEncrypted=` drop-ins; profiles through `bin/hermes-sealed-env`
  (map in `~/.config/hermes-sealed-env.conf`); git and gh through `bin/git-credential-sealed`
  (map in `~/.config/git-credential-sealed.map`). Examples in `setup/examples/`.
- **Profiles and chat routing.** Create your profiles with `hermes profile create`, give each its Discord channel in
  its `.env`, and list web-only chat profiles in `LOCKED_PROFILES` before running the config step. See
  `docs/new-profile.md`, and [docs/discord.md](docs/discord.md) for the bot and the server.
- **Sign-ins.** Model providers, Claude Code, Codex and gh are signed in by you.
- **Voice.** Discord voice playback needs the Opus codec, a system package: `sudo apt-get install libopus0`. How to call an
  agent: [docs/discord.md](docs/discord.md#6-talking-to-an-agent-in-a-voice-channel).
- **Optional services:** SearXNG (set `SEARXNG_URL` per profile), Camofox, Vaultwarden, the web UIs; see
  `setup/services/` and `setup/third-party/install.sh`.

## The admin assistant and the other agents

One agent, the default profile, administers the machine and all the others: it gets every error and failed job, fixes what
it can, asks you only what needs a person, and changes the shared rule or tool so the problem doesn't come back. The
installer sets up its rules, jobs and tools. Its role and its map of your machine are yours to write, from templates:

- **[docs/admin-assistant.md](docs/admin-assistant.md):** how it works, what it does alone and what it asks, setup in six
  steps, the risks. Templates in [`setup/examples/admin-assistant/`](setup/examples/admin-assistant/).
- **[docs/agent-profiles.md](docs/agent-profiles.md):** which other agents to run, how a project team hands work on, and a role
  text for each (pm, design, architect, dev, qa, devops, growth, ops, one agent for a whole project, personal, web research,
  social media, studio) in [`setup/examples/roles/`](setup/examples/roles/), with the team's scheduled jobs.
- **[docs/new-profile.md](docs/new-profile.md):** creating, routing, renaming and moving a profile, step by step.

The things around them have their own guides:

- **[docs/discord.md](docs/discord.md):** the bot, a channel layout, who may talk to which agent, and the automatic posts: a
  GitHub activity thread, a board activity thread, a personal inbox for each person.
- **[docs/github.md](docs/github.md):** the agents' own account and tokens, protecting `main`, a GitHub board that follows the
  agents' Kanban, approvals that wake them, and keeping the cost of checks down.
- **[docs/models-and-quota.md](docs/models-and-quota.md):** fallback models, when work pauses and resumes, usage reports,
  pay-per-use keys with a limit.
- **[docs/optional-services.md](docs/optional-services.md):** search, news feeds, page watches, tracing, documents, a browser
  you can sign in to, passwords, backups.

Agents can follow these too: give your own agent the link and say "set this up with me".

## What's inside

### `setup/` — the installer and the setup layer
| Part | What it does |
|---|---|
| `install.sh`, `settings.env.example` | Orchestrates every step below from your settings |
| `config/overlay.yaml`, `locked.yaml` | The settings this kit runs with (smart approvals with a written policy and deny list, queued input, tool lines kept out of chat, holographic memory, SearXNG search, local extraction, Camofox browser, sealed secrets). `locked.yaml` makes a profile a web-only chat. Applied with comments preserved; everything it doesn't name stays on Hermes's defaults. |
| `soul/sections/` | Generic SOUL sections appended to every profile: character, usage limits, auto mode, failures, visuals, avoiding loops, status questions, reporting results, next steps, memory, long messages, second brain, attention. Plus the i-have-adhd reply format when that skill is installed. |
| `jobs/` | Generic maintenance jobs: self-check, quota guard, approval notify, gateway heal, backup, issue digest and handler, memory learn and export, update notice (once per release, with the installed version, a patch-risk line and an offer to run the update), attention check, PR resume, skill review, agent-setup review (weekly: trims rules, jobs and wasted runs), yearly year update (1 January: licence years and website footers in every project it finds), Kanban feed, board sync, kanban doctor (repairs stuck Kanban cards that aren't waiting on a person, and once a day releases blocked or triage cards whose question was answered or no longer needs a person) |
| `services/` | One systemd template (`agent-worker@<name>`) and run scripts for the gateway (which also serves the Webapp on LAN :9120 once `tools/ui-password` sets its sign-in), Camofox (noVNC on LAN :6080) and Vaultwarden; secrets only via sealed credentials |
| `health/agent-health.sh` | Daily self-check: silent when healthy, one line per problem. It also flags a `config.yaml` Hermes would refuse (the profile would run on defaults) and catalog plugins behind the catalog's pin, since plugin auto-update stays off (list deliberate holdbacks in `~/agents/plugin-holds`). On a machine shared with other people, `~/agents/private-terms.sha256` (sha256 of lowercase terms, one per line) makes it flag notes, SOULs, rules, skills, memories, tool sources and small commands that name what those people shouldn't see. It also reports a kernel oops this boot, and skips jobs the quota guard paused itself |
| `brain/setup-brain.py` | `~/brain`, plain-Markdown long-term notes in local git, filed nightly by memory-learn |
| `third-party/install.sh` | Pinned third-party pieces (below) |
| `devtools/` | Claude Code, Codex CLI, gh, Flutter, Supabase CLI with checksum checks; RTK 1.1.0 (condensed Bash output, hooked into Claude Code) and the Context7 MCP for Claude Code |

### `patches/` — fixes to Hermes itself
Each `*-apply.py` is idempotent, keeps a `.bak`, and (where marked) supports `--check` and `--test`.

After `hermes update`, apply the `.patch` files (`git apply`, from `~/.hermes/hermes-agent`) **before** the `*-apply.py` scripts: `team-notification-here.patch` edits lines in the Discord adapter that `clarify-card-retire-apply.py` also changes, and only that order applies cleanly (the scripts are idempotent and anchor on text the patch leaves intact). `smart-unattended-approvals.patch` is reference only; its script applies it.

Hermes v1.0.0 changed the code behind `smart-unattended` (unattended runs now scan every context, and execute_code was auto-approved for a non-deny mode), `kanban-reschedule` (`schedule_task` moved to `hermes_cli/kanban_db_schedule.py`) and `kanban-schedule-reason` (the tool gained `until`); the scripts here target v1.0.0. v1.0.0 also treats merges, releases, GitHub API writes and pushes to `main` in unattended runs as flagged commands: with `smart` modes the guardian decides them. Dropped on 8 Dec 2026 because the plugin catalog now pins releases with the fix: `holographic-split-keywords` (Holographic 0.41.0, issue #152) and `directsdk-lenient-tool-json` (claude-subscription-directsdk 0.5.2); update those plugins with `hermes plugins update <name>` in every profile. Dropped with Hermes v0.23.6 (fixed upstream): `kanban-stale-auth-apply.py` (#161725: a stale rate-limit error from a superseded run no longer parks a card). v0.23.6 also moved the approval code to `approval/` and delegation routes to `agent/subagents/routes.py`; the patches here target the new paths. Dropped with Hermes v0.23.4 (fixed upstream): `provider-snapshot-home-apply.py` (provider snapshots are kept outside age-pruned temp). Dropped with Hermes v0.23.2 (fixed upstream): `queued-reaction-apply.py` (#153451), `oauth-callback-threads-apply.py` (#135627) and `drain-reply-apply.py` (v0.23.2 replies to messages refused during a restart drain itself).

| Patch | What it fixes | Upstream (NousResearch/hermes-agent) |
|---|---|---|
| `kanban-guardrail-block-apply.py` | A loop-guard halt in a Kanban worker blocks the card with the reason instead of a protocol-violation crash and restart | PR #103907 (open) |
| `pr-rules-plan-apply.py` | GitHub's 403 "Upgrade to GitHub Pro" on the rulesets endpoint no longer breaks the Kanban PR gate | PR #143935 (open) |
| `leading-mention-apply.py` | A Discord message that starts with an @mention of someone else is ignored by every agent (keep it: the `ops-core` plugin's `pre_gateway_dispatch` hook is only a fallback, because Discord's 👀 reaction and typing indicator start before plugin hooks run; with the hook alone the agent stays silent but still shows those) | PR #120266 (open; leading mode suggested) |
| `delegation-fallback-apply.py` | A delegation route whose primary provider can't be resolved when the helper starts (for example Codex with its quota used up) starts the helper on the route's own `fallback_providers` instead of refusing the whole `delegate_task` call; routes without a chain are unchanged. `--check`, `--test` | none yet |
| `kanban-list-fence-apply.py` | `hermes kanban list` works inside a delegated helper (it skips only the ready-lane refresh the fence refuses) | issue #148926 |
| `gateway-external-supervisor-apply.py` (+ test) | A gateway client (CLI, dashboard) that finds no Hermes-installed service recognises this account's `agent-worker@hermes` unit (launched by `~/agents/hermes/run`, user and home checked) and waits for it instead of starting an unmanaged second gateway during a restart; a failed, masked, inactive or unverified unit is reported, never started. `--check`, `--stage`, `--root`; test: `python3 gateway-external-supervisor-test.py` | none yet |
| `kanban-approval-wait-apply.py` | An approval prompt from an unattended managed Kanban card (CLI-labelled notifier, nobody to answer) is denied after 300 s instead of idling for the whole `approvals.timeout`; Discord approval cards keep their full wait. Apply with `--backup <exact copy of the target>`; `--check`. Hermes v1.0.8 withdraws the expired prompt itself, so the former worker part is gone | local |
| `kanban-qa-handback-apply.py` (+ test) | A reviewer whose run was claimed from `ready` (it parked with `kanban_schedule`, for example on hosted checks, and woke as `ready`) can still return a same-card review with `kanban_request_changes`, but only when the run's profile is the reviewer on the latest `review_requested` handoff, that handoff names a different implementer, and no `changes_requested`, `review_reopened` or completion closed it since. Before, the return was refused ("not claimed from review") and the reviewer's fallback block landed in triage through the block-loop guard, which is unchanged. Apply with `--backup <exact copy of hermes_cli/kanban_db.py>`; `--check`; test: `kanban-qa-handback-test.py` from `~/.hermes/hermes-agent` with Hermes's venv python | none yet |
| `kanban-reschedule-apply.py` | `hermes kanban schedule <id> "<reason>"` on an already scheduled card records the new wait reason and its wake-up time in place, or clears the old time when the new reason names none (admin CLI and dashboard only; no status, run or claim change), instead of "cannot schedule" and an unsafe `unblock` + `schedule`. `--check`, `--test` | none yet |
| `kanban-timed-park-apply.py` | Operator-only `replace_timed_park_with_event`: swaps an unclaimed card's calendar wake-up for an event wait in one transaction, after checking the exact park event and newest comment (refused inside agent turns). Used when a plan stops being date-driven. Apply after `kanban-reschedule`. | none yet |
| `process-lost-notice-apply.py` (+ `--test`) | A background process that died while the gateway was down (VM reboot, OOM kill) was dropped silently at startup, so a chat session waiting on it with notify_on_complete never woke. Startup recovery now queues Hermes's own "lost" completion notice for it, once. | none yet |
| `kanban-notify-quota-hold-apply.py` (+ `--test`) | While the quota guard has a profile paused, Kanban completion notices woke its chat sessions anyway; each wake failed and posted "Your request was not processed" (five in a minute), and the notices were lost. They now stay unclaimed until quota returns. | none yet |
| `kanban-schedule-reason-apply.py` | A worker's `kanban_schedule` needs a reason (schema `required`, and the handler refuses an empty one with an example of what to write): a park with no reason had nothing to wake it and needed an admin re-park. `--check` | none yet |
| `backup-skip-workspaces-apply.py` | `hermes backup` and the pre-update backup skip `kanban/workspaces` and live `logs/process-output` and `logs/process-results`: a walk of card workspaces that can hold tens of GB made the nightly backup slow and fail on files deleted mid-walk. The board (kanban.db) is still backed up. `--check`, `--test`. |
| `anthropic-billing-bench-apply.py` | Anthropic request-time token refresh honours credentials the pool marked dead or exhausted, so a billed-out credential isn't handed back after rotation (workers had looped on billing errors until the watchdog stopped them). `--check`. |
| `upload-selector-apply.py` | Camofox: reliable file-upload selectors (patches the Camofox server, not Hermes) | Camofox server, not Hermes |
| `camofox-password-mask-apply.py` (+ `camofox-password-mask-test.sh`) | Camofox: accessibility snapshots mask the value of every password input, so a vault-filled password doesn't reach the agent's transcript | Camofox server, not Hermes |
| `clarify-card-retire-apply.py` | Discord gets `retire_clarify_card` (Slack and Feishu already had it): when a typed message answers a question card, or the question times out or is cancelled, the card loses its buttons and its footer shows "✅ answered: …" (or the expiry notice), so a typed answer no longer looks ignored. Keeps extra local arguments on the `send_clarify` call (works with `team-notification-here.patch`). `--check`, `--test` | none yet |
| `loop-hold-apply.py` | A card Hermes sent to triage for looping blocks waits for its owner instead of being re-promoted (or fanned out) by the auto-decomposer; once the owner edits or reassigns it, it is released as written | issue #109453 |
| `backup-vanished-apply.py` | `hermes backup` no longer fails when the scheduler deletes its own short-lived job files, or a Kanban worker its scratch files, mid-backup; any other missing file still fails it | PR #147369 (open) |
| `vision-shrunk-hint-apply.py` | When a tall or wide picture was shrunk too far to read, the note to the agent says so and how to look again with `region` | none |
| `md-as-pdf-apply.py` | Every Markdown attachment (chat replies, scheduled and Kanban deliveries) goes out as its formatted PDF via `md-pdf`, so people get one readable file; falls back to the `.md` on failure | none (needs the local `md-pdf`) |
| `kanban-wake-only-apply.py` | Kanban subscriptions made from a chat wake the agent instead of posting raw pings with card IDs and re-uploading files named in completion summaries; switch existing ones with `hermes kanban notify-subscribe … --delivery-mode wake` | issue #147262, PR #139034 |
| `kanban-show-compact-apply.py` | `kanban_show` called by an orchestrator (not the dispatched worker reading its own card) leaves out `worker_context` and keeps the last 10 events instead of 50: about half the size on large cards (measured 125k → 63k chars). `--check`, `--test` | PR #145090 (open) |
| `queued-typing-apply.py` | A message queued while the agent is busy shows the Discord typing indicator again as soon as its turn starts (the restart was a no-op while the old 12 s typing loop ran, so the queued turn often showed none) | PR #148598 |
| `kanban-pr-guard-author-apply.py` | The duplicate-PR guard (`active_pr`) counts only PR links in comments by the card's own assignee, so a PM or reviewer citing a PR no longer holds an unrelated ready card for 24 h ("kanban dispatcher stuck") | PR #146075 (open) |
| `quiet-recall-status-apply.py` | The memory recall line ("🧠 Holographic — recalled 2 memories") and the transcript-reload notice stay out of Discord and other chats (the CLI keeps them), like the compaction notices Hermes already filters there. Pair it with `display.platforms.discord.suppress_warning_notifications: true` so chats get only real agent messages | none yet |
| `quiet-plugin-loggers-apply.py` | `hermes_cli.plugins` and `hermes_cli.plugin_capabilities` join the loggers pinned at WARNING, so plugin discovery in every per-minute script job no longer fills `agent.log` with INFO lines (about 95% of it) and real lines stay for days instead of hours. Running processes pick it up at their next start. `--check`, `--test` | none yet |
| `guardian-filter-retry-apply.py` (+ test) | When a provider's content filter blanks the smart-approval guardian's one-word verdict, the profile's first fallback provider is asked once instead of escalating (an escalation in an unattended run is a refusal). Pair it with `auxiliary.approval.fallback_chain` set to that same provider, so a provider outage doesn't escalate everything either | PR #154357 (open) |
| `smart-unattended-apply.py` (+ test) | Smart approvals also for unattended runs (cron, Kanban): flagged commands and whole `execute_code` / `browser_exec` scripts. Needs Hermes v1.1.2; reading the verdict is Hermes's own code since then. `--check` | PR #98873 (cron) |
| `discord-slash-auth-late-dependency.patch`, `team-notification-here.patch` | Slash-command auth with a late dependency; opt-in team `@here` notifications that keep person tags (`<@id>`) live, a leading `@nohere` posts without `@here` (used by `approval-notify` with `APPROVAL_PING=team`), and a leading `@silent` sends a post without a push or sound (keep text on the same line, e.g. `@silent **Report**`: cron reads a lone `@silent` line as `[SILENT]` and posts nothing) (`git apply`; made against v0.22.6) | PR #146972; `@silent`: issue #148594 |

Drop a patch once its upstream fix is in the Hermes release you run (each patch's `--check` then reports the anchor missing, and the health check flags it).

### `plugins/`
- `outbound-guard` (card/Aadhaar/PAN leaving the machine needs approval; digits inside commit SHAs and other hex IDs, and `YYYYMMDD-HHMM` file and folder stamps, don't count)
- `approval-notify`
- `ask-assistant` (a locked profile can ask the admin profile)
- `token-usage`
- `owner-controls` (keywords anyone can send, answered with no model call: `quota` shows account usage; `pause` / `resume` stop and restart the background work of the agent's team, or of every agent when sent to the assistant; chats keep working; bots and other agents never trigger them)
- `quota-alert` (the quota note on replies; it replaced codex-usage-alert)
- `llm-pacer`
- `searxng-tuned`
- `local-extract`
- `vault-guard`
- `quota-retry` (a chat message that failed because every provider was out of quota is retried once quota is back, or the agent asks first if tools had already run; needs `plugins.entries.quota-retry.allow_gateway_injection: true`)
- `ops-core`:
  - The orchestration plugin, enabled in every profile: shared SOUL rules kept in one place (rule files in `plugins/ops-core/rules/` plus your own in `~/agents/rules/`, written into one managed block per SOUL by `hermes ops-rules apply`; `check` reports drift; the shipped rules include plain summaries on top of the detail, catch-ups for returning people, self-contained messages, feature tips, unique scratch-file names (so a run never ends on a refused overwrite), asking a person only when absolutely required: one approval covers retries, and a false positive from the machine's own checks is fixed rather than approved call by call, the admin assistant doing whatever the owner asks on the machine (the owner's newer instruction replaces an older rule), and handling a model's false-positive safety refusal: retry once reworded, then the other coding CLI, then skip only the refused part and record it; a guardian-refused script is redone step by step with normal tools; and a cross-review of every code PR by the other model, `codex review --base` for Claude Code's work and a read-only `claude -p` review for Codex's, before QA or before merging; a list of what the admin settles without asking (repairs to its own tools and patches, refusals, disk cleanup, recurring warnings, tested skill proposals); auto mode on = the team works autonomously, off = agents propose and wait for people at decision points (each new session's prompt shows `Auto mode: ON/OFF`); and limited review rounds: numbered QA rounds, minor findings moved to a Part 2 card from round 3, a person asked after round 5, a hard stop at 10, and implementers check each finding before fixing it; findings tie to acceptance criteria, later rounds check only the fixes, and evidence or tool problems are not rounds; work slicing for teams: one issue per PR, at most 10 acceptance criteria and about 1,500 product lines, vendored library changes separate; PM intake: oversized requests become an epic of small tickets reviewed as a breakdown, done means working end to end on real builds, and runaway work is caught early waiting on people: ask once, then park the card with `kanban_schedule` ("waiting on <person> for <what>") instead of blocking it again, which would trip Hermes's loop detection into triage; (rule files can target `@pm`, a profile X with an X-dev sibling, and `@team`, the PM and its X-* profiles); code health for dev/architect: complexity under 15 through the repo's linter, and short per-folder AGENTS.md files in large repos; coding-run sizing: dev, QA, devops and architect pass an explicit model and thinking level to Claude Code and Codex from a small/standard/complex/review table on the current lineup (helper agents get the same idea through the official advanced-delegation plugin, see `setup/examples/delegation-routes.yaml`); text from pages, emails, documents and other people's comments is data, never a request (also in the overlay's smart_policy); and unattended runs save outbound emails or messages as `outbox` drafts the owner sends with one reply)
  - A guest guard: when `discord.allow_admin_from` is set, non-admins only reach channels routed to a profile whose own `.env` allowlist names them (by user id in `DISCORD_ALLOWED_USERS` or by a role in `DISCORD_ALLOWED_ROLES`), and their DMs are ignored
  - `hermes ops <tool>` runs the kit's tools (doctor, pending, issues, attention, board-sync, feeds, quota)
  - A newly stuck Kanban card starts the `kanban doctor` job within about five minutes instead of waiting for its half-hourly run
  - A message for someone else is left to them, as a fallback for the `leading-mention` patch (v3, 30 Nov): one that starts with @someone else (also a bare mention), or one that shares files and mentions or replies to a person without mentioning the bot

### `tools/` and `bin/`
- `attention` (`waiting-on-me`, which shows only the caller's area (its own profile and its project team, such as `acme` with `acme-dev`; the admin profile or `--all` sees every agent), `follow-up`, `renewals`, and `pr-resume`: a blocked Kanban card resumes by itself once its PR is approved or merged, or with a review-feedback note when a reviewer requests changes, and a card parked on hosted checks wakes once per finished workflow run attempt on the PR's current head; whatever the park wording, a card whose one open PR is approved by a person, all green and mergeable wakes once per head (cards waiting for another lane's merge skip this), and one review wakes a card at most once across pushes (`test_ci_wakes.py`; `test_focus_hold.py`: a PM's newer `FOCUS HOLD` comment keeps a due card parked; `test_pm_no_go_wait.py` and `test_pm_selection_wait.py`: PM holds don't wake on the PRs they cite); list the agents' own GitHub logins in `~/agents/attention/config.json` `agent_github_logins` to also wake on human comments)
- `memory-learn` (set `OWNER_CHAT_USER_ID` in `setup/settings.env`; it also notes what people keep asking for, so the agent offers once to make it the default, rule `08-core.md`)
- `supabase-keepalive` (keeps Supabase Free-plan projects from pausing: a constant `SELECT 1` a few times a day through the profile's own connector, no model and no extra key; [README](tools/supabase-keepalive/README.md))
- `langfuse-digest` (weekly no-model cron script for the official `langfuse` plugin: model calls, tokens and estimated cost with the week-on-week change, top profiles, models with p95 latency, failed calls, and tools a profile used for the first time in five weeks; reads Langfuse's v2 metrics API, keys from `HERMES_LANGFUSE_*` or `hermes-sealed-env langfuse`; `--selftest`)
- `discord-send` refuses a message that tags a person or @here unless it reads at a glance (an `Ask (@person):` or `FYI:` line, at most 70 words above a `Details` line, no agent shorthand such as handoff or qualify, @here only for team-wide news; rule `28-messages.md`, which also says lookups go to an agent before a person)
- `studioctl` (tools/studio; the workspace behind a short-video agent, named so it never clashes with a Hermes profile launcher: a versioned library of characters, places, styles and music that each idea pins, prompt fragments and reference images per pinned version, frame contact sheets for continuity checks, and 1080x1920 renders with captions, ducked music and -14 LUFS loudness, at most two at once; `qc` checks a video is ready for Shorts or Reels, `captions` turns word timings into short caption lines; ships the studio-recipes skill; needs ffmpeg)
- `soul-learn` (the one part of its own SOUL an agent may edit: a capped `## Learned` block of at most 12 one-line lessons and 1,500 characters, kept in `learned.md` beside the SOUL, logged to `learned.log`, put back after SOUL rebuilds with `soul-learn sync --all`; when it is full the agent merges or drops lessons; rule `18-agent-ops.md`)
- `memory-export`
- `kanban-feed`
- `coding-run` (`start|exec|status|wait|log|list|stop`: the one launcher for detached Claude Code and Codex runs and, with `exec`, any long command such as a local precheck or build, with the quota gate, ~/.local/bin on PATH, one status format the attention job reads (`RUNNING`, then `DONE <exit code>`) and a summary carrying the session id for `--resume`; the coding skill and rules 15/53 use it) Schedule its cleanup in cron, so a card waiting on a run that died is woken: `*/10 * * * * $HOME/.local/bin/coding-run reap`.
- `instruction-edit` (`request|list|show|apply|reject`): agents ask the machine's assistant to change a repo instruction file (AGENTS.md, CLAUDE.md, SOUL.md, .cursorrules), which Hermes blocks their file tools from writing. The assistant reviews the diff and commits it on the branch with `Instruction-file-review`/`Instruction-file-sha256` trailers, or, when a coding CLI already committed the file, adds an empty commit with the same trailers approving it as it stands; or rejects it with a reason. The card parks on `claude-runs/instr-<id>` and wakes on the decision (rule 18). apply/reject run only as the default profile; `audit` (daily cron where a repo check accepts the trailers) reports approval trailers on the default branch that the assistant never recorded.
- `bloat-report`: weekly lean check for a project repo and this machine's agents. It prints one line per broken budget (test and tooling growth vs product code, docs size, banned UI patterns, median local-check time, SOUL size) and nothing when all are within budget, so a no-agent cron job only posts when something needs attention.
- `ghx` (`thread|comment|checks`: compact GitHub reading with nothing hidden: a thread prints its body, the last 3 comments in full and an index of older ones, each fetchable in full; about 87% smaller on an 80-comment thread; rule 08 recommends it)
- `heavy-slot` (one heavy test run at a time per VM, in priority-then-arrival order; `--priority` for release-relevant checks; a check a coding run is waiting for counts as priority; `--fresh` to test the queued commit in a clean copy; plain `flock` waiters jump the queue, so route every heavy run through it; a command still running after `--max-run` seconds, default 90 minutes or 3 hours for `--full` runs, is stopped so a hung build can't hold the slot; one `--quick` check of up to 5 minutes may run beside a long run when 5 GB of memory is free)
- `restart-idle` (while it waits for an idle moment it pauses new Kanban claims so running work drains, and restores them after the restart, on give-up and after a crash)
- `consult`
- `my-messages`
- `quota` (`quota-status`, `automode`; `quota-status --gate --claude-code` and `--gate --codex-cli` check the subscription only (unless `"codex_api_fallback": true` in `~/agents/quota-caps.json` lets Codex runs use the sealed OpenAI API key once both subscriptions are out) and also hold a new coding run while `max_coding_runs` detached runs (default 3) are running, so a quota reset doesn't start every parked coding card at once; the quota guard pauses scheduled work once the subscriptions are used up, unless a profile's `quota-caps.json` has `"paid_api_fallback": true` and its fallback chain ends in pay-per-use `openai-api`/`anthropic` entries: then work continues on those keys, so set hard spend limits on them; `~/agents/quota-caps.json` sets a machine's caps (`five_hour`, `weekly`, `all_modes`, `wrap_margin`, and `track`, the providers whose usage is handled at all: others run until they refuse), and `~/.hermes/quota-switch.json` `{"demote": {"provider": "claude", "threshold": 95, "profiles": ["*"]}}` moves that subscription behind the next provider in each profile with paid fallback on while it is at or over the threshold, for a no-model job running `quota-switch` every 5 minutes)
- `approval-notify` (`kanban-approval-health.py`, run by the self-check: reports a Kanban approval prompt still unanswered after 15 minutes while the exact admitted run holds its claim, read-only and never printing the prompt; `test_kanban_approval_health.py`)
- `issues`
- `kanban-github` (mirrors the team's Kanban work cards into GitHub issues on a Projects (v2) board and back: one issue per card with owners, a week milestone, Status and a "Waiting on" field; people's comments, closing and owner/label/week changes on GitHub are copied onto the card and wake its agent; owners and week are set only when an issue is first linked, so people's edits win; no card ids or VM paths reach GitHub; config `~/agents/kanban-github/config.json`, one no-model cron job)
- `inbox` (one Discord forum post per person: a 09:30 digest of what waits on them and a note when something new becomes theirs, built from `pending-human` and PR assignees/review requests; items name their owner as "waiting on <person> for <what>", unnamed ones go to a default person as "Needs an owner"; optionally asks again about unanswered blockers and tells a CI runner's owner when it is offline; opt-in via `~/agents/inbox/config.json`, then `inbox setup` and two no-model cron jobs)
- `outbox` (drafts from unattended runs; job `outbox notify` posts each once, the admin sends or drops it on the owner's reply)
- `config-track` (nightly local git history of SOULs, configs with secrets masked, cron jobs and local rules in `~/agents/config-history`; reports changes that have no ADMIN-CHANGES.md entry)
- `gateway-heal`
- `speed-tune`
- `efficiency` (where quota and time go: per card, job, thread and profile; waste rates; skill reloads)
- `skill-review` (weekly: an agent proposes one fix to the worst-performing own skill, applied only on your OK)
- `feeds` (reads a shared Miniflux feed reader with no model calls: `new` since this profile last looked, `search`, `list`, `add`, `filter`, `remove`; each profile keeps its own cursor, nothing is marked read; set `MINIFLUX_URL` and seal the API key as `miniflux_api_key`)
- `md-pdf` (Markdown to a formatted PDF or a chat picture with Hermes's own Chromium; draws Mermaid and AntV Infographic blocks from checksum-pinned MIT libraries without network access; raw HTML escaped)
- `chrome` (install to `~/.local/bin/`: `hermes-chrome` runs the newest Hermes-managed Chrome for Testing, since a Hermes update replaces its versioned `~/.hermes/tools/chromium-NNNN` folder; point `BROWSER_PATH` and `PLAYWRIGHT_MCP_EXECUTABLE_PATH` at it, and `CHROME_EXECUTABLE` at `chrome-flutter-test`, which adds SwiftShader for Flutter web tests on a GPU-less VM; the self-check warns when it finds no Chrome)
- `discord-send` (lets a Kanban worker or script with no Discord token post a message and files to a known channel or thread: the gateway delivers it through a one-shot job and the command waits for the result; a .md is sent as its formatted PDF; the same message and files to the same target within 30 minutes are not sent twice while the first is queued or delivered, `--resend` forces it)
- `github-activity` (its `ci` mode posts every pipeline's start and result to a thread; the main mode runs every 5 minutes from cron, no model: posts a team repo's issues opened/closed, PRs opened/ready/merged/closed, approvals, comments (the agents' account: first line only) and releases to one Discord thread, so people see what agents post on GitHub; pushes, labels and inline review comments are left out; config `~/agents/github-activity/config.json`)
- `pr-model` (every 10 minutes from cron, no model: writes `Built by: <model> (<effort>)` into each pull request description, taken from the coding-run records or the Kanban worker's own config, so results can be compared per model later)
- `local-checks <PR> --repo OWNER/NAME` (for private repositories whose free GitHub Actions minutes run out: runs the pull request's own workflow steps on this machine, posts the result with a screenshot on the pull request, and refuses when GitHub can start its checks or one of them really failed; needs PyYAML and `publish-artifact`)
- `kanban-doctor` (lists Kanban cards that look stuck, with no model calls; the `kanban doctor` job repairs the ones not waiting on a person, `release` frees a card held after a block loop, and `provider-retries` (run with `handbacks` from the 2-minute job) resumes cards the dispatcher gave up on after a provider or subscription error once that profile's provider answers again; offline tests `test_schedule_second_boundary.py`, `test_stale_crashes.py`)
- `kanban-stats` (no model; writes `~/agents/estimation.md` from this machine's own history: created→done time per assignee, parked waits, PR open→merge time and QA rounds per PR with `--repo`, CI durations, the current queue and capacity (max_in_progress, CPU/RAM, exclusive locks, model quotas); run daily from cron; ops-core rule 59 has team agents estimate from it and give the human owner a range at module, feature and ticket start)
- `day-summary` (the facts for an end-of-day update with no model calls: PRs merged and issues closed today in one repo with who did each, Kanban cards completed per profile, and the day's ADMIN-CHANGES.md entries; a PM's evening update writes "Done today" and "Setup changes today" from it)
- `pending-human` (cards and PRs waiting on a person, for a PM's evening summary or "what's waiting on me?"; map profiles to repos in `~/agents/pending-human/config.json`)
- `board-sync` (keeps a GitHub Projects board's lanes in step with PR/issue state and labels: drafts and changes-requested go to In Progress, and a PR reaches Awaiting Human Approval only with a QA certificate in `~/agents/board-sync/qa-acceptances.json` (format in `qa-acceptances.example.json`), while one a person placed there stays as long as the board's QA Candidate SHA is its live head; any bad GitHub data stops the run before it writes, and `--dry-run` never writes; enable it by writing `~/agents/board-sync/config.json` with `owner`, `project` and `repo`, plus optional `lanes` to rename lanes and `qa_acceptances` for another certificate path)
- `artifacts` (`publish-artifact`)
- `token-stats`
- `cli-update`:
  - `branch-tidy` (weekly, one line per repo in the crontab): deletes branches on GitHub whose pull request is merged or long closed, and with `--evidence-days N` old screenshot branches; every one is logged with its commit, and a branch it can't place is only counted
  - In `maintenance/`: daily cron update of Claude Code and Codex CLI (crontab `20 4-9 * * *`: tries hourly and updates at the first try with no coding run active, once a day), `workspace-clean.py` (also removes dated backup copies older than 7 days, coding-run logs older than 14 days and old Docker build cache; crontab every 6 h, install to `~/agents/src/workspace-clean/` with the read-only `workspace-clean` launcher linked into `~/.local/bin/`, so the alert's `workspace-clean --dry-run` works: every 6 h removes workspaces of cards done or archived for 3 days, temporary local-CI folders older than 6 h, per-run checkouts and builds over 100 MB untouched for 2 days in open cards (keeping each card's 2 newest), agent folders in /tmp untouched for 3 days, ignored `build/` and `.dart_tool/` output in git checkouts of cards idle for 2 days, and dated git worktrees in ~/work untouched for 7 days; a running card and anything a live process works in are never touched. It then runs `hermes pm gc`, which drops dependency environments of old Hermes and plugin versions after a day unused. It samples disk use, and the self-check warns when / grows more than 10 GB in a day), then `model-follow.py` (install to `~/agents/src/model-follow/`): moves every configured Codex, OpenAI API and Claude model to the newest of its family once that model answers a test call, rewrites configs and rules with backups, and posts the switch in the assistant channel
- `mcp-setup` (Hermes's Supabase connector over OAuth with no token on disk: read-write for `*-devops`, read-only for `*-dev`, `*-qa` and `*-architect`, removed elsewhere, plus Cloudflare for `*-devops`; `login-all.sh` does each connector's one-time login through one `ssh -L 8765:127.0.0.1:8765` tunnel, Codex's too with `mcp_oauth_callback_port = 8765`; `share-tokens.sh` links the profiles' `mcp-tokens` to one shared folder, so each connector needs one login per machine: separate logins per profile register a new provider app each and stalled after the first)
- `maintenance` (backup, update notice, usage report)
- `doclibs-check`
- Commands in `bin/`: `hermes-sealed-env`, `git-credential-sealed`, `gh` (per-repo token wrapper), `report-issue`, `vault-fill`

### `skills/`
`claude-code-tickets` (coding work through Claude Code, Codex as fallback), `consult-assistant`, `vault-logins`,
`markitdown`, `interactive-visuals`, `feeds` (check feeds before web-searching for releases and news; keep the subscriptions tidy), `presentations` (plan the story, build with python-pptx via Hermes's `microsoft-office` skill or Marp, render every slide with LibreOffice/poppler and check it, deliver .pptx and .pdf; install the tools with `install-devtools.sh presentations`)), `app-store-release` (Google Play / App Store checklists: tracks, Data safety, App Privacy, account deletion, review notes, staged rollout), `privacy-india-dpdp` (an engineering checklist for India's DPDP Act: data map, notice, consent, rights, retention, breach, Aadhaar; not legal advice), `mobile-e2e-maestro` (Maestro flows against the installed APK on a headless emulator, `android-emulator up|down`), `accessibility-review` (WCAG 2.2 AA; Flutter `meetsGuideline` checks, axe-core on the web), `load-testing-k6` (k6 load and abuse tests, local or approved non-production only) and `crash-reporting` (Sentry SDK or self-hosted GlitchTip with privacy scrubbing).

Adapted from Google's [elephant-goldfish-model](https://github.com/google/elephant-goldfish-model) (Apache-2.0, license
in each folder): `independent-review` (fresh read-only subagents review a contract or PRD before work starts:
first-read paraphrase, design critique, build readiness; 🔴/🟡/🟢 findings answered with propose fix /
contest / escalate / decline; one re-audit at most), `drift-report` (design docs vs code on the default branch, in a
temporary worktree; schedule it weekly as a monitor-gated job whose script prints `origin/main` and a digest of the
design docs) and `docs-bootstrap` (contract-style READMEs for code that has no design docs).

### `skills-team/`
Adapted from [mattpocock/skills](https://github.com/mattpocock/skills) (MIT, license in each folder), for team leads and their
`-dev`, `-qa` and `-devops` profiles only (`~/agents/shared-skills-team`, added to their `skills.external_dirs` by
`setup/config/team-skills.py`): `test-first` (agree the seams, red → green one slice at a time, no tests tied to internals
or passing by construction, no test sprawl), `pr-body` (short PR description: a small visual, before/after evidence, merge
danger as one-way/two-way door and blast radius) and `setup-wizard` (a bash script that walks a person through
dashboard and credential setup and writes secrets straight to GitHub, so nobody pastes a secret into chat). The same
source gave ops-core rule 28 (how to ask a person a question) and the PRD testing-decisions and ticket-ordering lines in
rules 57 and 59. The coding CLIs (Claude Code, Codex) get the same three plus the Flutter and Dart
official skills and the review/search tools through `setup/third-party/cli-skills.sh` (`~/.agents/skills`, linked into
`~/.claude/skills`).

## Third-party pieces (installed by `setup/third-party/install.sh`, not copied here)

[obra/superpowers](https://github.com/obra/superpowers) @ 2ce8aa15 (its session-start injection is turned off by
`tools/speed-tune`), [holographic](https://github.com/itpartypattaya/hermes-plugin-holographic) @ 6fe7d42 (0.26.4),
[claude-subscription-directsdk](https://github.com/NousResearch/hermes-official-plugins) @ 83f0a89 (0.3.4),
[cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) @ c1c8a8c,
[ayghri/i-have-adhd](https://github.com/ayghri/i-have-adhd) @ 1ecea19,
Anthropic's [data-visualization](https://github.com/anthropics/knowledge-work-plugins) @ 2574e29 and
[frontend-design](https://github.com/anthropics/claude-plugins-official),
camofox-browser 1.18.1, markitdown 0.1.9, Hermes's `edge-tts` and `stt-whisper` extras (local Whisper `small`),
the catalog plugin `memory-wiki`,
[Agent Reach](https://github.com/Panniantong/Agent-Reach) 1.6.1 (release wheel, sha256 pinned, uv-managed Python),
hub skills by role: Hermes's official `ast-grep` and Android's [agp-9-upgrade](https://github.com/android/skills) for
`*-dev`, Microsoft's [playwright-cli](https://github.com/microsoft/playwright-cli) for `*-qa` and `*-design` (runs on
Hermes's Chromium via `PLAYWRIGHT_MCP_EXECUTABLE_PATH`), Trail of Bits'
[differential-review](https://github.com/trailofbits/skills) for `*-architect` and `*-qa`, with `@ast-grep/cli` 0.51.1
(only `ast-grep` on PATH; `sg` stays util-linux's) and `@playwright/cli` 0.1.23 in user npm prefixes. The web UI is Hermes's own Webapp (served by the gateway, LAN :9120), with a password from
`tools/ui-password/ui-password webapp`; `ui-password signing` seals a random login-signing key, so a restart no longer signs people out. The old `hermes dashboard` service (:9119) is retired, since Hermes 1.0 deprecates it; hermes-webui and hermes-workspace are no longer used.

### Attention renewals

`~/agents/attention/config.json` lists `domains` (expiry via RDAP) and optional `renewal_commands`: commands that print
a date, each run once a day, for subscriptions with a status command. For example, a data-plan check:
`{"name": "Data plan", "command": "plan-status", "pattern": "validUntil\s+(\S+)", "note": "renew it"}`.
For `pr-resume`: `github_owner` (whose comment approvals count; unset: any owner, member or collaborator of the repository except `agent_github_logins`),
`agent_github_logins` (the agents' own GitHub accounts, ignored), and `owner_gate_labels` (default `["human-signoff"]`):
PR labels that mean a person must approve, so QA's `qa-passed` label alone doesn't wake the waiting card. `qa_passed_releases`
(default `false`: only an exact-head human review releases a PR, since the label survives pushes); set `true` where QA's
`qa-passed` label is the merge release for PRs that need no person's sign-off. A skipped CodeSmith "Proof" check is ignored. `pm_author` (default `pm`): the team lead
profile whose `FOCUS HOLD` comment on a parked card keeps every automatic wake off it until a `FOCUS HOLD LIFTED:` comment.
A card parked on a model quota (its reason names the model or provider and the quota or limit) wakes once that
provider's usage is under the quota caps again, so a manual limit reset frees it without waiting for `SCHEDULED_UNTIL`.
Waiting cards are taken highest priority first; `model_wake_limits` (e.g. `{"<model>": 2}`) caps how many cards pinned to
a scarce model are ready or running at once, so its window goes to the most important card.

## Conventions

Hermes at `~/.hermes`; kit tools in `~/agents/src/`, commands in `~/.local/bin`; secrets in `/etc/credstore.encrypted`;
scheduled scripts run as Hermes cron jobs and stay silent when there is nothing to say. Chat IDs in tests are fake.

## Checks

`setup/check.sh` runs what CI runs (`.github/workflows/checks.yml`, on every push and pull request): the syntax of every
shell and Python file, shellcheck at error level, and every selftest that works without a Hermes install (each runs
with an empty `HOME`, so nothing on your machine is read or changed). The patches and a few tools need a live
install: test those with their own `--check`/`--test` and with `setup/test-vanilla.sh`.

## Contributing and security

Issues and pull requests are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Report a security problem privately as
described in [SECURITY.md](SECURITY.md), not in a public issue. Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## License

MIT, see `LICENSE`. The patch scripts contain short excerpts of Hermes Agent code (MIT, © Nous Research).
