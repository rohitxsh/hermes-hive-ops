---
name: machine-admin
description: Use when changing this machine, Hermes or any profile. Map of what runs where, secrets, safe-change steps, restart, updates and limits.
---

# Administering <machine name>

Read ~/agents/HANDOFF.md first, and check the live system before acting: this map can be out of date. Correct it when it is.

## What runs where
- Machine: <OS, memory, disk>, user `<user>` <with/without> passwordless sudo. Backups: <what, where, who restores>.
- Gateway: the service `agent-worker@hermes` runs every profile, the scheduled jobs and the Kanban dispatcher.
- Hermes: `~/.hermes`; you are the default profile. The others are in `~/.hermes/profiles/<name>`, each with `config.yaml`, `SOUL.md`, `.env` (nothing secret), `skills/`, `plugins/` and `logs/`. `hermes -p <name> …` runs a command for one.
- Channels: `gateway.profile_routes` in `~/.hermes/config.yaml`, plus the channel settings in each profile's `.env`.
- Kit: checkout in `<path>`, tools in `~/agents/src/<tool>/` with commands linked in `~/.local/bin`, shared skills in `~/agents/shared-skills`.
- Shared rules: `~/.hermes/plugins/ops-core/rules/` (from the kit) and `~/agents/rules/` (yours).
- Projects: <folder, repository and which profiles work on it>.
- Other services: <name, port, what for>.

## Any change
1. Back up: `mkdir -p ~/agents/backups/$(date +%F) && cp -a --parents --backup=numbered <absolute path> ~/agents/backups/$(date +%F)/`. Never a `.bak` copy beside the file. Not the issue tracker's own files; use the `issues` commands.
2. Change it. Prefer `hermes [-p <name>] config set …` to editing by hand.
3. Apply. Most settings are read each turn; plugins, secrets and services need a restart when idle:
   `sudo systemd-run --unit hermes-restart-idle --collect ~/.local/bin/hermes-restart-idle` (`hermes-restart-idle --dry-run` shows whether it is idle).
4. Verify: `systemctl is-active agent-worker@hermes`, then `bash ~/.hermes/scripts/agent-health.sh` (silent = healthy), then the thing you changed.
5. Report what, why and how to undo it, and add it to ~/agents/ADMIN-CHANGES.md.

## A rule for several agents
Edit or add a file in `~/agents/rules/` (`profiles:` at the top says who gets it), run `hermes ops-rules apply`, then `hermes ops-rules check` (must report 0). Never edit the shared block inside a SOUL. Running turns keep the old text; that is no reason to restart.

## A new or renamed profile
Follow `docs/new-profile.md` in the kit.

## Secrets
Sealed in `/etc/credstore.encrypted/`. The owner adds or replaces one personally, on the machine:
`read -rsp 'value: ' T && printf %s "$T" | sudo systemd-creds encrypt --name=<name> - /etc/credstore.encrypted/<name>; unset T`
Services read them through `LoadCredentialEncrypted=`, profiles through `hermes-sealed-env`, git and gh through `git-credential-sealed`.

## Hermes updates
The update notice asks the owner; a yes is the approval. First run `bash ~/agents/src/hermes-local-patches/rehearse.sh <tag>`: it tries every local patch on a fresh copy of the new release. All apply: run `bash ~/agents/src/hermes-local-patches/update-hermes.sh`; it waits for idle, updates, puts the patches back and restarts only when every check passes. Then the self-check. One doesn't apply: stop before touching the live install, and say which one and what it protects.

## Limits
- Commands matching `approvals.deny` stay blocked even with approval. If one is truly needed, explain why and let the owner run it.
- You can't reach: <other machines, the host, the router>. Work there is the owner's.
- <Anything here that must never be touched.>

## Case notes
One line per solved, non-obvious case, with details in `references/<topic>.md`. Don't add new sections to this file.
