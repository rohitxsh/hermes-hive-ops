# Optional services: search, feeds, page watches, tracing, documents, browser and passwords

The kit works without any of these. Each one replaces a paid API, saves model calls or gives you a view you lack. Add one when
you miss it. Most need a small computer with Docker on your network; a Raspberry Pi is enough for the first three.

| Service | What it gives the agents | Set it up |
|---|---|---|
| [SearXNG](https://docs.searxng.org) | Web search without an API key | Turn on its JSON output (`search.formats` in `settings.yml`), then `SEARXNG_URL=http://<host>:<port>` in every profile's `.env`. A sealed `brave_search_api_key` is used only when it fails |
| [Miniflux](https://miniflux.app) | Release notes and news without searching for them | Seal its API key as `miniflux_api_key`, set `MINIFLUX_URL`. Agents use `feeds new`, `feeds search`, `feeds add`; each keeps its own place |
| [changedetection.io](https://changedetection.io) | "Tell me when this page changes" without a model re-reading it | Watch the page there, and subscribe to its RSS feed or have it notify a chat channel. Keep your own watches and the agents' in separate groups |
| [Langfuse](https://langfuse.com) | Which agent, model and tool uses the time and tokens | `hermes plugins install langfuse`, its keys, and `HERMES_LANGFUSE_BASE_URL` for your own server. Set `HERMES_LANGFUSE_CAPTURE=metadata` to record sizes and costs but no text. `langfuse-digest` posts a weekly summary |
| Docling | PDF, Word and scans to text, locally | `setup/devtools/install-devtools.sh docling`, then `sudo setup/services/install-services.sh "$USER" docling`; agents use `docling-convert` |
| Camofox | A browser with a screen you can open to sign in yourself | `sudo setup/services/install-services.sh "$USER" camofox`, then `ui-password vnc`. The view is `http://<machine's LAN address>:6080/vnc.html` |
| Vaultwarden | Logins agents may fill in without seeing them | `sudo setup/services/install-services.sh "$USER" vaultwarden` and the `vault-logins` skill |
| Hermes Webapp | Chats, board and jobs in a browser | `ui-password webapp`, then `http://<machine's LAN address>:9120` |

## Rules that kept this safe and quiet

- **Nothing open to the internet.** Keep services on your LAN or a VPN, with a firewall, and a password even there.
- **Agents know the address people use.** Tools often report `localhost`. Add a line with the machine's real address to
  a rule in `~/agents/rules/`, or agents send people links that don't open.
- **One owner per service.** Say in the admin's map of the machine who updates it. Images that run for years are where the
  security holes are; a tool such as [Diun](https://crazymax.dev/diun/) tells you about new versions.
- **Don't run it because it exists.** An unused service still needs updates, memory and attention. Remove it.

## Backups

- `hermes backup` runs nightly (the `hermes backup` job): profiles, skills, sessions, jobs and sign-ins in one zip in
  `~/hermes-backups`. It contains secrets: keep it private.
- Copy it, or the whole VM, to another disk. Try one restore before you need it: `hermes import <zip>` on a spare machine.
- `config-track` keeps a daily history of rules, settings and jobs, so "what changed yesterday?" has an answer.
- The sealed credentials open only on the machine that sealed them. After moving to a new machine, seal them again.
