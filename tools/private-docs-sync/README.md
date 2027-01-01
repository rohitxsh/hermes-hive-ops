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

Agents give the GitHub link along with every image, Markdown file or PDF they share: `private-docs-sync --link <path>`
prints it, syncing first when the repo doesn't have the current version (ops-core rule 28). A file already on its own
repo's main gets that link. One from outside the synced folders, such as a scratch folder, is first copied to
`~/agents/shared-files`; keep that folder, because deleting a copy breaks its link. Keep the repo private and never add
collaborators: team-visible documents belong in the project repos.

The mirror only ever holds the agents' copy: commits someone else pushes are overwritten at the next run
(a force-push with a lease on the fetched head) and reported once. A global pre-push hook that refuses
force-pushes to main needs an exception for the mirror's remote, e.g.
`case "$2" in *hermes-private*) exit 0 ;; esac` before its checks.
