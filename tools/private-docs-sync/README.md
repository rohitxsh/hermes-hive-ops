# private-docs-sync

Mirrors the agents' working documents (the folders they write that no project repo holds) into one private GitHub repo
per machine, so the owner can read everything on GitHub. A no-model cron job runs it every few hours. It copies only
changed files, skips scratch, cloned checkouts, backups and big files, keeps anything gitleaks flags out of the repo
(reported by path only, once), and pushes only when something changed.

    install -m 755 private-docs-sync ~/.hermes/scripts/private-docs-sync.py
    ln -s ~/.hermes/scripts/private-docs-sync.py ~/.local/bin/private-docs-sync
    # write ~/agents/private-docs.json (see the script's docstring), then:
    hermes cron create "20 */3 * * *" "Private docs mirror (no model)" --name "private docs sync (every 3 h)" \
      --deliver discord:<admin channel> --script private-docs-sync.py --no-agent

Agents give the GitHub link along with a document they share: `private-docs-sync --link <path>` prints it, syncing
first when the repo doesn't have the current version (ops-core rule 84). Keep the repo private and never add
collaborators: team-visible documents belong in the project repos.
