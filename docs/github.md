# GitHub for the agents: account, access, board, checks and activity

How to give agents their own GitHub account with limited access, turn a GitHub project into the team's dashboard, and keep
people in charge of what gets merged. Read [discord.md](discord.md) for posting GitHub activity into chat.

## 1. Give the agents their own account

Use a separate GitHub account for the agents, not yours. People can then see who wrote what, an approval from you means
something, and you can cut the agents' access without touching your own. One account for all agents on a machine is enough:
each comment says which role wrote it.

- **Organization repository:** invite the account to the organization with write access, not as an owner.
- **Repository on your personal account:** add it as a collaborator.
- Turn on two-factor sign-in, and keep its password and recovery codes yourself. The agents only ever get tokens.

## 2. Tokens

One token per repository, so a leak or mistake stays small.

| Where the repository is | Token |
|---|---|
| An organization the account is a member of | Fine-grained, resource owner = the organization, only that repository. The organization may have to approve it |
| Someone's personal account, or as an outside collaborator | Classic with `repo`: GitHub doesn't accept fine-grained tokens there. It reaches every repository the account can, so give the account few |
| Projects boards, for `gh project` | Classic with `project` only, sealed as `github_token_projects` |

Fine-grained permissions that cover this kit: **Contents**, **Issues** and **Pull requests** read and write; **Actions** read, or
write if agents may re-run checks. Add **Workflows** only if agents may change CI files. Leave out Administration and Secrets:
then no agent can switch off a rule that limits it.

Seal each token, and name the repository it belongs to:
```bash
read -rsp 'token: ' T && printf %s "$T" | sudo systemd-creds encrypt --name=github_token_acme - /etc/credstore.encrypted/github_token_acme; unset T
echo '<org/repo> github_token_acme' >> ~/.config/git-credential-sealed.map
git config --global credential.https://github.com.helper "$HOME/.local/bin/git-credential-sealed"
git config --global credential.https://github.com.useHttpPath true   # the helper picks the token by repository
gh pr list -R <org/repo>                              # works without `gh auth login`
```
`bin/gh` passes the right token for each command, and a repository that isn't in the map gets none. Write the expiry dates down
where you will see them; `renewals` lists the ones the attention job watches.

## 3. Protect the main branch

In the repository's **Rules**, for `main`:

- pull request required, no direct pushes, no force pushes, no deletion;
- the checks that must pass (tests, build, secret scan);
- linear history, if you like squash merges.

A private repository on GitHub's free plan has no such rules. Then a local pre-push hook that refuses `main`, a line in the
project's rules and `gh pr merge --match-head-commit <sha>` are what you have; they stop mistakes, not bad intent.

Whether a person must approve every pull request is your choice. Either require one approval, or let the agents merge after
their own QA and require a person only for risky ones. For the second, leave the approval count at 0 and use the
`human-signoff` label below. GitHub doesn't let an account approve its own pull request, so agents sharing one account can't
fake a second reviewer.

Also turn on secret scanning with push protection where your plan has it, and security-update pull requests from Dependabot.

**Labels the tools read:** `qa` (being checked), `qa-passed`, `changes-requested`, `human-signoff` (a person must approve).
Create them once with `gh label create`.

## 4. The board: a dashboard for people

Agents work on Hermes's Kanban board. People shouldn't have to learn it, so two small jobs keep a GitHub Project in step.
Neither uses a model.

- `kanban-github` mirrors each work card to one issue with owner, labels and status. When someone comments, closes or
  reassigns the issue, the card gets it and its agent wakes. No card ids or machine paths are copied.
- `board-sync` moves the cards of open pull requests: draft, in review, QA, waiting for approval, done.

1. Create a Project (board view) in the organization or account. Its **Status** field needs these options: Backlog, Ready, In
   Progress, In Review, QA Review, Awaiting Human Approval, Paused, Blocked, Needs Clarification, Done. `Waiting on` is added
   by the sync. Note the project number from its address.
2. `~/agents/board-sync/config.json`: `{"owner": "<org>", "project": <number>, "repo": "<org/repo>"}`. Try
   `~/agents/src/board-sync/board-sync --dry-run`, then run `setup/install.sh --steps jobs`, which creates its job.
3. `~/agents/kanban-github/config.json`:
   ```json
   {"repo": "<org/repo>", "owner": "<org>", "project": 1, "people_from": "~/agents/inbox/config.json",
    "exclude_assignees": ["default"], "default_assignee": "<your login>",
    "role_labels": {"acme-dev": ["area:app"], "acme-devops": ["area:ci"]}}
   ```
   See everything it would create with `~/agents/src/kanban-github/kanban-github plan` before the first real run. Then:
   ```bash
   printf '#!/bin/sh\nexec /usr/bin/python3 "$HOME/agents/src/kanban-github/kanban-github" sync\n' > ~/.hermes/scripts/kanban-github.sh
   chmod 755 ~/.hermes/scripts/kanban-github.sh
   hermes cron create "*/15 * * * *" --name "kanban github sync" --deliver local --script kanban-github.sh --no-agent
   ```

On a public repository, set `private_terms` in that config: cards whose text matches it are not copied. Only comments of the
repository's owner, members and collaborators, and of the people in your config, reach a card; a stranger's stay on GitHub.

## 5. Let approvals wake the agents

A card parked on a pull request wakes by itself when the pull request is approved, merged, gets change requests, or its checks
finish (`attention pr-resume`, every 5 minutes). For that it must know who is a person. In `~/agents/attention/config.json`:
`"agent_github_logins": ["<agents' login>"]`, and `"github_owner": "<your login>"` if only your approval counts. Without the first,
an agent's own comment could count as an approval. Reviews and comments of people outside the repository never count.

## 6. Checks and their cost

Private repositories have a limited number of free GitHub Actions minutes, and a team of agents uses them up faster than people do.

- Keep pull requests draft until they pass locally, and skip heavy jobs on drafts
  (`if: github.event.pull_request.draft == false`).
- Use path filters, `concurrency` with `cancel-in-progress`, and `timeout-minutes` on every job.
- Don't run the same checks again on `main` when the exact same files already passed.
- Set a spending limit in GitHub's billing settings. File storage has its own allowance: keep artifacts for a few days only.
- After you raise a limit, uploads can still be refused for up to 12 hours. Try again then, before you look for another cause.
- When the minutes are gone: `local-checks <PR> --repo <org/repo>` runs the pull request's own steps on your machine and posts the
  result. It refuses while GitHub can run them.
- A self-hosted runner executes whatever a pull request contains. Use it only for private repositories, on a machine without
  credentials, and name its owner under `runners` in the inbox config, so someone hears when it goes offline.

## 7. Small things worth having

| What | How |
|---|---|
| Which model wrote each pull request | `pr-model <org/repo>` from cron every 10 minutes adds a `Built by:` line |
| Release news in chat | [release-announce](../tools/release-announce/README.md) |
| The agents' own documents, readable on GitHub | [private-docs-sync](../tools/private-docs-sync/README.md) mirrors them to a private repository |
| Long threads and check results, cheap to read | `ghx thread <number>`, `ghx checks <PR>` |
| Changes to `AGENTS.md` and similar | `instruction-edit request`: the admin assistant reviews them, agents can't write them |
| A summary of the day | `day-summary --repo <org/repo> --agent-logins <agents' login>` |

## Check it

1. As an agent: "open a test issue, then a draft pull request that fixes a typo". The issue appears on the board and in the
   activity thread, written by the agents' account.
2. If you set up rules for `main`, try a direct push with the agents' token. It must be refused.
3. Approve the pull request as yourself. Within about 5 minutes the agent's card wakes.

## What we learned

- Put decisions on the issue, not in chat. The next agent reads the issue.
- One status comment, edited, beats ten new ones. People stop reading a noisy issue.
- An approval belongs to one version. If only `main` was merged in and the change is the same, let it carry over, or you
  approve everything twice.
- Read a check before you require it. A required check that never starts blocks every merge.
