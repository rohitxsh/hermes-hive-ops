# Changelog

Notable changes. Versions follow [semantic versioning](https://semver.org/): a major version widens what the kit is for or
needs a manual step from you, a minor version adds tools, patches or rules, and a patch version only fixes them.
The public history starts at 3.2.1: the code of earlier versions is no longer published, only the notes below.

## Unreleased

- Agents give a GitHub link with every image, Markdown file or PDF they share (rule 28). `private-docs-sync --link` works for a file in
  any folder now: it copies the file to `~/agents/shared-files` and links the mirrored copy, or links the file's own repo when its
  main branch has the same version. Links with spaces in the name work too.
- Agents stop waiting to be asked the same thing again (rule 08): when someone repeats a request the agent could have handled
  unasked, it offers once to make it the default. `memory-learn` spots repeats across two weeks of chats, and the admin agent also
  sees what the owner asked several agents, so it can offer one change for all of them.
- New `supabase-keepalive`: keeps Supabase Free-plan projects from pausing with one constant read a few times a day, through the
  connector the profile already has.
- Self-check: the local kit copy follows a rewritten kit history by itself and says so when local edits block it (it used to stay old
  without a word, and current tools were then reported as drift). `plugin-holds` takes `name@pin` to skip one reviewed version.
- `kanban-github`: `local_only_cards` keeps exact cards off the board.
- `coding-run`: background subagents of a Claude Code run get two hours instead of Claude Code's default ten minutes after the last turn.
  If they are still cut off, the run ends as `DONE 76` with `UNFINISHED` in its summary, never as a clean `DONE 0`.
- `kanban-doctor`: a card that waits for another card's pull request is no longer reported as an unasked question when that other
  card already asks a person about the same pull request.
- `quota`: a paid API key that was empty at its last probe stays marked as empty after its refusal has scrolled out of the log.
- `kanban-github`: milestone steps may carry a letter (`Milestone step: 03a`).
- Self-check: quiet about a pinned kernel for the first 48 hours of a trial boot of the newer one.
- New `branch-tidy`: deletes branches on GitHub that nothing needs any more, each logged with its commit.
- `drift-report` also covers READMEs, guides and runbooks, and corrects them in one docs-only pull request. Rule 59: a pull request
  updates the documents it makes outdated, and pictures go into git as small WebP files.
- New yearly job `yearly year update` (1 January, second try on the 4th): the admin agent finds the projects its agents work on and
  brings licence years and website footers up to date, one small pull request per project.

## 3.2.4 — 2027-01-01

- `issues handled <id> asked|blocked` needs a note that names who it waits on and the question, or starts with
  "No person needed:". Status updates without a question used to appear in the owner's inbox as "Needs you". Update the
  issue handler job's prompt from `setup/jobs/issue-handler.md` too.
- `release-announce` links straight to the Android download and says how to install it over the current app.
- `quota-status` and the quota guard notice a paid backup that ran out of balance (`HTTP 402`). It used to read as
  "answering now", so scheduled jobs kept starting and failing. The subscription behind it now takes its place in the order.
- `workspace-clean` removes the emulator disks of finished cards in `~/work/tmp` after a day (about 2 GB each).
- Skills: Android tests of short network drops and private emulators, a safer first Play Store release, and handling complaints
  and records requests under Indian privacy law.
- The character section for agents (`setup/soul/sections/05-character.md`) is calmer and franker, allows a little dry wit when
  things go well, and applies to conversation only. Existing agents keep their old section: replace it by hand if you want it.
- `inbox` tells people when a card they already had asks a different question. It remembered only the card, so the new question
  waited for the next daily list. The delivery rule says to name everyone who should get a question before "for", not in brackets.
- `android-emulator lock -- <command>` gives a run the machine's only emulator and makes others wait their turn. The test queue
  lets two runs overlap, so agents used to reserve time slots by message. `up` holds the same lock while the phone runs.
- `quota-retry` no longer answers a failed request again when the same person has sent the same message in another thread. It used
  to answer twice, or in a thread that was already deleted.
- The delivery rule tells QA cards to name the issue they guard (`Issue: #N`), so the board sync doesn't close a feature issue
  when only its implementation is done. The sync already understood the line, but no rule asked for it.
- Android guide: one private emulator per account, resumed from a named snapshot, instead of switching Android users.
- `interactive-visuals`: how to draw a full architecture diagram, and "built" beside "planned" on one layout.

## 3.2.3 — 2026-12-31

- The self-check reports a profile whose copy of a kit plugin differs from the default profile's copy. Updating by hand and
  forgetting the other profiles left them without the 3.2.0 and 3.2.1 fixes in `outbound-guard` and `local-extract`. If you
  copied only the default profile's plugins, copy them to every profile now.

## 3.2.2 — 2026-12-31

Fixes found in daily use.

- `outbound-guard` no longer takes the middle of a session ID (a UUID) for an Aadhaar number.
- `coding-run exec … -- codex review` waits for a free coding slot and the ChatGPT subscription like any other coding run.
- `coding-run --resume` refuses a session started under another Claude login at once, and the summary shows Claude's own error.
- `local-checks` decides between a quick and a long run from the pull request's files, and a stop lets the running step
  remove its local database first.
- `inbox` shows the question of a recorded admin decision, not the first sentence of its background.
- The example admin assistant keeps its backups in `~/agents/backups/<date>/` instead of beside each file.

## 3.2.1 — 2026-12-30

More hardening from a second security review.

- `local-extract`: a web page with a very long run of spaces could stall the gateway for hours. It is read in one pass now.
- `kanban-github`: a close or reopen by someone without access to the repository no longer reaches a card, and only issues
  written by people of the repository are linked to one.
- `vault-fill --ref/--selector` fills passwords into password fields only. `vault-guard` profiles fill through the approval
  button only.
- `overlay.yaml` denies agents a direct `hermes-sealed-env` or `git-credential-sealed get`. Existing installs: add the two
  lines to `approvals.deny` of each profile.
- `outbound-guard` also finds a card number followed by its expiry date or security code, or written with dots.
- `attention`: a QA pass no longer carries over when a binary file of the pull request changed.
- `github-activity`: nested or broken-up links can't be disguised either. `md-pdf` loads nothing from the internet.
- `claude-code-tickets`: an outsider's issue is never handed to a coding run as it is.
- The self-check reports a plugin copy with local edits (`LOCAL-EDITS`) that is behind the kit: put the hash it names in
  that note after merging by hand.
- `kanban-github` finds the week of a card in any month and year.
- Comments, rules and examples are shorter and free of dates and one-off incidents.

## 3.2.0 — 2026-12-30

A security release. Update if a repository your agents watch or mirror is public.

**Only people of the repository count on GitHub**

- `attention`: approvals, change requests, review comments and QA verdicts count only from the repository's owner, members and
  collaborators. Before, with `github_owner` unset, anyone who could comment could approve. "Looks good, but don't merge
  yet" is no longer an approval.
- `kanban-github`: only comments of those people, of the people in your config and of the repository's own workflows are
  copied onto cards, where an agent acts on them.
- `local-checks` refuses pull requests from forks, because their code would run as this machine's user.

**Secrets**

- `outbound-guard` also finds a card, Aadhaar or PAN number at the start of a line, after a tab or sent as a plain number,
  and checks `git -C <folder> push`.
- `vault-fill` always talks to the browser on this machine; `CAMOFOX_URL` is ignored. `hermes-sealed-env` and
  `git-credential-sealed` always read their map from `~/.config`, so a caller can't name other credentials.
- `overlay.yaml` denies agents a direct `systemd-creds decrypt`; the kit's tools still decrypt for themselves.
- The log files of vault fills are created readable by their owner only.

**What agents can do to each other and to you**

- `discord-send`: an attachment's file name can't run as a command, and quoted text can't attach a file.
- `soul-learn --profile` works for the admin only.
- `outbox` shows the exact command "send" runs.
- `instruction-edit` refuses paths that lead out of the project through a symlink.
- Rule 31: a copied "Merge approval" line counts only when its link shows that an approver wrote it.
- `github-activity` posts titles and comments without disguised links.

**Your network**

- `docling-convert` checks every redirect and `local-extract` the final address, so a web page can't lead them to addresses
  inside your network. `md-pdf` loads no `http://` images.
- `vaultwarden.run` listens on this machine only. For Bitwarden apps on your LAN set `VAULTWARDEN_BIND` to the machine's address.

**Other changes**

- `kanban-github`: `product_terms` names screens that sound like board words ("report card"), so their titles stay.
- `usage-report` and `release-announce` show the machine's own time zone.
- Removed: the old `smart-unattended-approvals.patch` (use `smart-unattended-apply.py`) and a wait type in `attention` made
  for a single project.
- The workflow's actions are pinned to exact commits.

## 3.1.0 — 2026-12-30

Every development project can now have the same three activity threads in Discord: the board, GitHub, and pipelines.

**Coming from 3.0.0**

1. Run `setup/install.sh --steps tools,plugins,patches,health`, then `hermes ops-rules apply`.
2. Restart the gateway when no agent is working, so the updated Kanban patch loads.
3. Optional: set up the pipeline thread, see [CI activity](docs/discord.md#ci-activity). Nothing changes until you do.

**Pipelines in their own thread**

- New `github-activity ci`: one line when a pipeline starts and one when it ends, with where it ran, how long it took and a
  link. It covers GitHub Actions on any runner (GitHub's, Blacksmith, your own), checks other services put on a branch you
  name, such as Cloudflare builds, and checks agents run on the machine itself.
- Runs GitHub refuses because the Actions minutes or budget are used up say so, instead of looking like failures.
- With `"ci_feed": true`, CI failures no longer fill `#assistant`.

**Several projects on one machine**

- `github-activity add OWNER/REPO CHANNEL_ID PREFIX` creates a project's three threads and adds the settings.
- New repositories under `~/work` get their pipelines posted without any setup, and the self-check names projects that have no
  threads yet.

**Waiting and asking**

- Re-parking a scheduled card also updates its wake-up time. Before, it could still wake on the old date.
- `inbox` shows the whole question with its reason and link, not only the topic.
- `kanban-doctor` no longer reports a missing go-ahead when the card waits for a pull request whose review is already
  requested.
- A fault seen again on an open issue gets a fix card when nobody is working on it.

**Upkeep**

- `workspace-clean` stops forgotten headless test browsers started by Flutter once they are over 24 hours old and nothing
  uses them.
- `local-supabase start` says when it is only waiting its turn.

## 3.0.0 — 2026-12-29

The kit now covers the whole agent team, not only the machine: how to set up the assistant that administers it, which other
agents to run, and how they hand work to each other.

**Coming from 2.5.0 or older**

1. Update Hermes Agent to v1.1.2 or newer with `patches/update-hermes.sh`. It restarts only when every patch check passes.
2. Run `setup/install.sh --steps bin,tools,plugins,skills,health,jobs`, then `hermes ops-rules apply`.
3. By hand: delete `threshold_tokens` under `compression` in each profile's `config.yaml`. The kit used to set it to 200,000
   tokens, which made long cards compact far too often. The Hermes default now applies.

**The admin assistant and the other agents**

- [The admin assistant](docs/admin-assistant.md): the agent that gets every error and failed job, fixes what it can and asks
  you only what needs a person. How it works, how to set it up, and the risks.
- [Agent profiles](docs/agent-profiles.md): which other agents to run and how a project team passes work on.
- Templates to start from: role texts, an admin skill, a handoff file, project rules and the team's scheduled jobs.

**Guides for the setup around the agents**

- [Discord](docs/discord.md), [GitHub](docs/github.md), [models and quota](docs/models-and-quota.md) and
  [optional services](docs/optional-services.md).
- Voice calls use Hermes's own `/voice join`. The kit no longer installs the `hermes-talk` plugin; an installed copy stays.

**Pull request checks without Actions minutes**

- New tool `local-checks`: when a private repository has used up its free GitHub Actions minutes, it runs the pull request's
  own checks on your machine and posts the result with a screenshot.

**Work that keeps moving by itself**

- One "approve the PRs" in a work thread covers every pull request of that work, including later ones. Checks, QA and the
  agents' security review still apply, and production deploys keep their own approval.
- `attention` wakes cards that wait on each other or on a card that already merged, and no longer mistakes products, months or
  issue numbers for people.
- Before a long wait, agents look for another route. A go-ahead nobody was asked for now reaches a person.

**Safer installs**

- A second `install.sh --steps config` keeps the deny patterns and plugins you added to a profile. Before, it replaced them
  without a word.
- `setup/check.sh` fails when a rule, job or skill names a command the installer doesn't link, and a new install passes its
  own self-check.

**Upkeep**

- `workspace-clean` also removes unused emulator disks, old board copies and worktrees whose pull request is merged.
- The self-check reports overdue follow-ups and every forgotten test database, and mentions outdated plugins only on Saturdays.
- `board-sync` retries a short loss of the connection to GitHub.
