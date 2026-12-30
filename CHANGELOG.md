# Changelog

Notable changes. Versions follow [semantic versioning](https://semver.org/): a major version widens what the kit is for or
needs a manual step from you, a minor version adds tools, patches or rules, and a patch version only fixes them.
The public history starts at 3.2.1; earlier versions are no longer published.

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
