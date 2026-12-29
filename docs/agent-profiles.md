# Agent profiles: which agents to run, and role texts to start from

A profile is one agent: its own role, channel, memory, skills and permissions, behind the one gateway. This page lists the
kinds of agents this kit is used with, and has a role text for each. Copy one, replace every `<...>`, and cut what you don't
need. Like the [admin assistant guide](admin-assistant.md), it is written for people and for agents.

Start small: the admin assistant and one working agent. Add another when one agent's channel, tools or permissions
no longer fit the work, not to have more of them. Every agent spends quota on its own rules in every turn.

## Which one for what

| Agent | For | Keep in mind |
|---|---|---|
| [Admin assistant](admin-assistant.md) | The machine, Hermes and all other agents | The only one with admin rules; only its owner commands it |
| [One agent for a whole project](../setup/examples/roles/solo-maintainer.md) | A small or open-source project | The cheapest way to build something; no independent QA |
| [A project team](#a-project-team) | A product with users | 4 to 8 profiles that pass tasks on through Hermes's Kanban board |
| [Personal assistant](../setup/examples/roles/personal.md) | Your own life: plans, comparisons, drafts | Private notes; no admin rights; it prepares, you send |
| [Web research chat](../setup/examples/roles/web-chat.md) | Reading pages nobody has checked | Locked: web only, so a hostile page finds no tools to use. Name the profile `random`: the shared rules and the self-check skip that name |
| [Social media](../setup/examples/roles/social-media.md) | Posts with a fixed look and rhythm | Every post is approved by a person |
| [Studio](../setup/examples/roles/studio.md) | Short videos and pictures, also with guests | Paid generation needs provider keys; link the tool: `ln -s ~/agents/src/studio/studioctl ~/.local/bin/` and copy `tools/studio/skills/` into the profile's `skills/` |
| An agent with sensitive access | A vendor, payments, a mailbox | Read "Guests and sensitive profiles" in [new-profile.md](new-profile.md) first |

## A project team

```mermaid
flowchart LR
  P(["People"]) <--> PM["pm<br/>what and why"]
  PM --> DES["design<br/>screens and words"] --> ARC["architect<br/>how, cost, risk"]
  PM -->|"no screens"| ARC
  ARC -->|"major: approval first"| PM
  PM -->|"approved"| DEV["dev<br/>tickets, coding CLI, merge"]
  ARC -->|"small"| DEV
  DEV -->|"draft PR"| QA["qa<br/>tries to break it"]
  QA -->|"changes requested"| DEV
  QA -->|"passed"| DEV
  DEV -.->|"needs a release"| OPS["devops<br/>builds and releases"]
  DEV -.->|"after a merge"| GR["growth<br/>docs and launch"]
```

| Role | Role text | Start with it? |
|---|---|---|
| `<project>` (the lead) | [pm.md](../setup/examples/roles/pm.md) | Yes |
| `<project>-dev` | [dev.md](../setup/examples/roles/dev.md) | Yes |
| `<project>-qa` | [qa.md](../setup/examples/roles/qa.md) | Yes: the agent that wrote something is a poor judge of it |
| `<project>-architect` | [architect.md](../setup/examples/roles/architect.md) | Yes, once there is a database or an API |
| `<project>-design` | [design.md](../setup/examples/roles/design.md) | When there are screens |
| `<project>-devops` | [devops.md](../setup/examples/roles/devops.md) | When you release |
| `<project>-growth` | [growth.md](../setup/examples/roles/growth.md) | Near launch |
| `<project>-ops` | [ops.md](../setup/examples/roles/ops.md) | When there is a company to run |

If you leave a role out, move its lines to the one next to it: without design, pm writes the screens; without an architect,
dev writes the contract.

**The names matter.** The shared rules pick profiles by name: `acme` is a team lead because `acme-dev` exists, `acme-*` is its
team, and `*-dev`, `*-qa`, `*-devops` and `*-architect` get the coding rules. The lead, dev, qa and devops also get the team
skills. An agent with another name that writes code, such as one agent for a whole project, goes in
`~/agents/rules/coding-profiles`, one name per line.

**What the team gets from the kit** (`plugins/ops-core/rules/`), so the role texts don't repeat it: message style (28), auto mode,
which decides whether the team may go on without asking (31), coding runs (53), splitting work (57, 59), review rounds (60), recorded decisions (62), Kanban handling (79), cost and
performance (85), supplied designs (86), failure paths (88) and keeping effort in proportion (89).

## Set one up

1. Create it. Your first one has nothing to copy from, so make it new and let the kit fill it:
   `hermes profile create <name> --no-alias --description "<purpose>"`, then
   `setup/install.sh --steps plugins,third-party,config,soul,brain`. Later ones can be cloned from it. The channel, `.env`,
   route and checks are the same for both: [new-profile.md](new-profile.md), sections 3 to 6. For the first route, copy the
   server and channel IDs in Discord (turn on Developer Mode, right-click, Copy ID). No server yet: [discord.md](discord.md).
   Agents that work on a repository also need [github.md](github.md).
2. Put the role text in the profile's `SOUL.md`, under the first paragraph, with every `<...>` replaced. In a clone it takes
   the place of the old `## Role` section. Only what is true for this agent belongs there.
3. Rules for the whole team (which changes need a person, screen sizes to check, where documents live) go in one file,
   `~/agents/rules/<number>-<project>.md`, with `profiles: <project> <project>-*` at the top; start from
   [project-rules.md](../setup/examples/project-rules.md). Then `hermes ops-rules apply`.
4. Product decisions go in the project's own issues and documents, never in a SOUL or rule: they change more often.
5. For a web research chat, name it in `LOCKED_PROFILES`, for a personal agent in `PRIVATE_PROFILES`, both in
   `setup/settings.env`, and run `setup/install.sh --steps config,soul,brain`. Don't clone a web research chat: it would keep
   the other agent's instructions.
6. For a team, run `setup/install.sh --steps config,soul` once all its profiles exist, so they get the team skills. Then add the
   [scheduled jobs](../setup/examples/roles/team-jobs.md): auto mode, the evening update, the weekly lean and drift reviews, and
   the machine's crontab. Auto mode is off until you run `automode on <project>`: while it is off, the team proposes new work and
   merges, and waits for your answer.
7. Restart when idle and run the self-check. Then give the team one small feature and follow it from pm to merge before you
   trust it with more.

## What we learned running teams

- One module at a time. Several features at once mostly produce conflicts and waiting.
- Small PRs matter more than a better model or more thinking: large ones came back from QA far more often.
- A person approves the plan once, before coding. After that, questions to people are for decisions only a person can make.
- "Merged" is not "works". Report what someone can use, and test it where they use it.
- When a card bounces a third time, the ticket is wrong. Split it or decide something; don't run it again.
- Write a decision down where the next agent looks, or it will be asked again.
