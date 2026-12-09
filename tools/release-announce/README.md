# release-announce

Posts each new GitHub release of an app to a team channel, with a short changelog, so people know a new web deploy
or APK is out and what it contains. No model: a no-agent Hermes cron job runs it and delivers what it prints.

The post lists the version (`beta/v1.0.0+279` reads as 1.0.0-beta.279), the web link (when that release channel has
one, noting if the web deploy workflow hasn't run for it yet), which release asset holds the APK, and the first
sentence of each user-facing change from the release notes (at most 10; "Behind the scenes" items skipped; "Known
issue:" items listed separately), with a link to the full notes. One release per run; the first run only records the
existing releases.

Install:

    install -m 755 release-announce.py ~/.hermes/scripts/
    cat > ~/agents/release-announce.json <<'JSON'
    {"repo": "owner/app", "app": "App", "web": {"beta": "https://app.example.com/"}, "web_workflow": "pages-deploy.yml"}
    JSON
    hermes cron create "*/15 * * * *" "Release announcements (no model)" --name "release announce" \
      --deliver discord:<channel-id> --script release-announce.py --no-agent

Write release notes for people: each bullet's first sentence says what changed for someone using the app.
