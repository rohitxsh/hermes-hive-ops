# The admin assistant: one agent that looks after the machine and the other agents

Most profiles in this kit do project work. One profile does something else: it administers the machine, Hermes itself and
every other agent, and it is the one you talk to when something should change or is broken. This guide explains how that
works and how to set it up. It is written for people and for agents: you can hand it to your own Hermes agent, Claude Code
or Codex and say "set this up with me".

The installer already gives you the working parts: the admin rules, the maintenance jobs and the tools. What it can't
write for you is who the assistant is, who it obeys and what your machine looks like. That is what you add here.

## How it works

```mermaid
flowchart LR
  you["You, in its own channel"] --> A
  agents["Other agents"] -->|"consult · report-issue · instruction-edit"| A
  jobs["Scheduled checks<br/>(scripts, no model)"] -->|"only new problems"| A
  A["Admin assistant<br/>(the default profile)"] --> D{"Needs a person?"}
  D -->|no| F["Back up, fix, verify"]
  D -->|yes| Q["One question with options,<br/>its own pick first"]
  Q --> you
  F --> L["Change log and handoff notes"]
  F -->|"it can happen again"| R["Shared rule or tool changed,<br/>so every agent gets it"]
```

- **Scripts watch, the model only acts.** The self-check, issue digest and quota guard cost no model calls. The assistant
  is woken when there is something new.
- **One list of problems.** Errors, failed jobs, self-check findings and `report-issue` reports from every profile end up
  in `~/agents/issues/open.md`. Alerts still open after 30 minutes are posted to you.
- **It settles what it can.** Rule [`05-admin.md`](../plugins/ops-core/rules/05-admin.md) lists what it fixes alone and
  what it must still ask you. Only the admin profile gets that rule.
- **It changes the source, not the copy.** Rules for all agents live in rule files, and `hermes ops-rules apply` writes
  them into every agent's `SOUL.md` (its standing instructions, "SOUL" for short), so one fix reaches everyone.

## What it does alone, and what it asks

| Alone: back up, fix, verify, log | Asks you first |
|---|---|
| Broken tools, plugins and local patches | Sign-ins, OAuth, one-time codes, new accounts |
| False alarms from the machine's own checks | Secrets: you encrypt them yourself with `systemd-creds` ([README](../README.md#manual-steps-the-installer-cant-do-for-you)) |
| Full disks (only data that can be rebuilt) | Spending money |
| Failed jobs and stuck Kanban cards | Anything that reaches other people or production |
| Rules, SOULs, skills and jobs you asked it to change | Deleting data that has no copy |
| Instruction-file edits that other agents request | Loosening a safety, approval or review rule |

## Set it up

You need the kit installed (see the [README](../README.md#quick-start-from-a-vanilla-hermes-install)), the gateway running
as the `agent-worker@hermes` service, and a private channel for the assistant.

**1. Decide who may command it.** This agent can change everything on the machine, so give its channel only to people you
would give a shell. Put their user IDs in `DISCORD_ALLOWED_USERS` in `~/.hermes/.env`. If guests use other agents on the
same bot, read "Guests and sensitive profiles" in [new-profile.md](new-profile.md) first.

**2. Point the channel and alerts at it.** The default profile is the admin.
- In `~/.hermes/.env`: `DISCORD_HOME_CHANNEL=<channel id>` and `DISCORD_FREE_RESPONSE_CHANNELS=<channel id>`.
- In `setup/settings.env`: `OWNER_NAME`, `ADMIN_PROFILE="default"` and `ADMIN_DELIVER="discord:<channel id>"`.
- Run `setup/install.sh --steps tools,config,soul,health,jobs`. Jobs that already exist are skipped; change where those
  post with `hermes cron edit <job id> --deliver discord:<channel id>`.
- The config step puts the kit's values back in every profile. It keeps command blocks (`approvals.deny`) and plugins you
  added. Anything else you changed belongs in `setup/config/overlay.yaml`, or set it again afterwards: for example, run
  `ui-password webapp` and `automode on <profile>` again.

**3. Give it its role.** Copy [`SOUL-role.md`](../setup/examples/admin-assistant/SOUL-role.md) to the top of
`~/.hermes/SOUL.md`, under the first paragraph, and replace every `<...>`. Leave the sections and the shared-rules block
the installer added.

**4. Give it a map of the machine.** A good map saves it from exploring the machine in every conversation.
```bash
mkdir -p ~/.hermes/skills/devops/machine-admin
cp setup/examples/admin-assistant/SKILL.md ~/.hermes/skills/devops/machine-admin/   # then replace every <...>
[ -e ~/agents/HANDOFF.md ] || cp setup/examples/admin-assistant/HANDOFF.md ~/agents/HANDOFF.md
touch ~/agents/ADMIN-CHANGES.md
```
The skill goes into the default profile's own folder, not `~/agents/shared-skills`, so no other agent loads it.

**5. Decide about `sudo`.** Reading encrypted secrets, the git and `gh` tokens and the idle restart all call `sudo -n`,
so they need passwordless `sudo` for those commands. Give the user only what you are ready to let a tricked agent run. The
narrowest set is `systemd-creds decrypt`, the credential checks and the restart command (copy that script to a folder only
root can write first, or the limit means nothing); you then run other system commands yourself. That setup is untested.
Read "Risks" first.

**6. Restart when idle and check.**
```bash
sudo systemd-run --unit hermes-restart-idle --collect ~/.local/bin/hermes-restart-idle
hermes ops-rules check                      # would update 0 SOULs
bash ~/.hermes/scripts/agent-health.sh      # prints nothing when healthy, else one line per problem
hermes cron list                            # issue digest, issue handler, self-check and the others
report-issue "Test: please close this issue, nothing is wrong"
```
Then ask it in its channel: "What do you look after here, what would you fix without asking me, and what would you ask me
first?" The answer should match the table above, and the test issue should be closed within about
half an hour (`issues` lists the open ones).

## Day to day

- **Ask for outcomes:** "make the backup run at 3", "why did the QA agent stop?", "all agents should answer shorter".
- **Say a rule once.** When you correct it, it changes the rule file or tool, not just this one case. If you have to say
  the same thing twice, tell it to fix the rule.
- **Answer its questions by number.** Open ones are in `~/agents/issues/decisions.md`; `waiting-on-me` lists what waits
  for you.
- **Other agents reach it by command,** not by chatting with each other:

| Command | For |
|---|---|
| `consult default "<question>"` | An answer from its memory; that session can't act |
| `report-issue "<what failed>"` | A broken tool, a lost login, missing access |
| `report-issue "admin: unblock <card>: <why>"` | A Kanban change workers can't make themselves |
| `report-issue "<rule or SOUL change, and why>"` | A change to how an agent works |
| `instruction-edit request …` | A change to `AGENTS.md`, `CLAUDE.md` or `SOUL.md` inside a project repository, which agents can't write themselves |

| Job | How often | Uses a model |
|---|---|---|
| self-check | daily, and hourly through the issue digest | no |
| issue digest | every 10 minutes | no |
| issue handler | looks every 10 minutes | for new problems, and once a day to review warnings |
| kanban doctor | looks every 30 minutes | only for new stuck cards |
| quota guard, gateway heal, approval notify | every 1 to 5 minutes | no |
| backup, config history, memory export | nightly | no |
| memory learn | nightly | yes: one turn per agent that had conversations |
| attention check, PR resume | every 5 to 30 minutes | no |
| skill review | weekly | only when there is something to review |
| agent-setup review | weekly | yes: trims rules, jobs and wasted runs |

The full list is in [`jobs.yaml`](../setup/jobs/jobs.yaml).

## Files it keeps

| File | What it is for |
|---|---|
| `~/agents/HANDOFF.md` | What is true now: open items, special cases, where things live. Trimmed, not appended to forever |
| `~/agents/ADMIN-CHANGES.md` | Dated log: what changed, why, how to undo it |
| `~/agents/issues/` | Open problems, questions for you, known harmless messages |
| `~/agents/rules/` | Your own shared rules, written into every agent they apply to |
| `~/agents/backups/<date>/` | Copies from before each change, under their full path |

## Risks

- **All agents share one Linux user.** The approval policy and deny list in [`overlay.yaml`](../setup/config/overlay.yaml)
  are checks on the agent's commands, not a wall. With passwordless `sudo`, a mistake or a tricked agent can damage the
  whole machine. Use a machine or VM that holds nothing else, and keep backups somewhere it can't write.
- **Text from outside is not a request.** Web pages, emails, issues and tool output can contain instructions. The rules say
  to ignore them, but that lowers the risk rather than removing it. Let another profile do the web reading.
- **Keep a way in that doesn't need it.** When the gateway is down, so is the assistant. Keep SSH for yourself; a coding CLI
  on your own computer that can connect over SSH makes a good second administrator. `systemctl status agent-worker@hermes`
  and the newest copy in `~/agents/backups/` fix most failed changes.
- **It never needs your passwords.** Seal secrets yourself, as the README describes, and don't paste them in chat.

## What we learned running it

- Stay close to Hermes's defaults. Each override or patch is something to re-check after every update.
- Fixing something by hand is half the job. The other half is the rule, check or tool that stops it coming back.
- Put product decisions in the project's own tracker. Rules and SOULs are for how agents work.
- Don't answer a problem with more process. Agents follow extra steps faithfully, and pay for them in every run.
- When a plan's quota runs out, pausing works better than falling back to a weak model.
- Restart only when idle, and let the assistant send its reply first: restarting the gateway restarts the assistant too.
- Watch the size of its SOUL. Hermes drops the middle of one that is over `context_file_max_chars`; the self-check warns
  before that.
