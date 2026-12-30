# The Discord server: bot, channels, people and automatic posts

How to set up the server your agents live in, which channels are worth having, and what posts into them by itself. Written for
people and for agents: give your admin assistant the link and say "set this up with me". Creating the bot, inviting it and
adding people are yours to do; it can do the rest.

## A layout that works

```text
Agents (category, only the people who work with the agents)
  #assistant     the admin assistant: alerts, failed jobs, machine questions. Only its owner writes here
  #<project>     the team lead (pm): requests, status, the evening update
     thread "github-activity"    what happens on GitHub, posted every 5 minutes
     thread "board-activity"     what happens on the agents' Kanban board
  #design  #architect  #dev  #qa  #devops      one channel per agent
  #inbox         forum, one post per person: what waits on them
General (everything else: people talking to people, no agents)
```

- One channel per agent. Every message starts its own thread, so two requests never mix.
- Keep feeds in threads, not channels. People can mute or leave a thread, and the agents' channels stay readable.
- One small project needs `#assistant` and one project channel. Add the rest when a second person or agent needs them.
- Another group (friends, a client) gets its own category with its own role, never a channel in this one.

## 1. Create the bot

1. On the [Discord developer portal](https://discord.com/developers/applications): **New Application**, then **Bot**.
2. Under **Privileged Gateway Intents**, turn on **Message Content Intent** and **Server Members Intent**.
3. **Reset Token**, and seal it without pasting it anywhere else:
   `read -rsp 'token: ' T && printf %s "$T" | sudo systemd-creds encrypt --name=discord_bot_token - /etc/credstore.encrypted/discord_bot_token; unset T`.
   The gateway service and the feeds below read this one credential. Don't put it in an `.env` file as well.
4. Invite it with the scopes `bot` and `applications.commands` and these permissions: View Channels, Send Messages, Create
   Public Threads, Send Messages in Threads, Embed Links, Attach Files, Read Message History, Add Reactions, and for voice channels also
   Connect, Speak and Use Voice Activity. Add Manage Channels only while `inbox setup` creates the forum (or create the forum yourself).

Never give it Administrator. Hermes's own [Discord guide](https://hermesagent.com/docs/user-guide/messaging/discord) has the
screens.

## 2. Channels and access

1. Create a role, for example `agents-team`, and the category. On the category, deny **View Channel** to everyone and
   allow it for the role and the bot. Channels inside inherit it.
2. Give access by role. Adding or removing a person is then one click, and nothing names people one by one.
3. Turn off **Create Invite** and **Mention everyone** for the everyone role.
4. Copy the server, channel and user IDs (Settings, Advanced, **Developer Mode**; then right-click, Copy ID).

Seeing a channel is not the same as being allowed to command the agent in it. Hermes checks its own list:

| Who | Where to allow them |
|---|---|
| You | `DISCORD_ALLOWED_USERS` in `~/.hermes/.env` |
| The team | The same list, or `DISCORD_ALLOWED_ROLES=<role id>`, in `~/.hermes/.env` and in each agent's own `.env` |
| A guest for one agent | "Guests and sensitive profiles" in [new-profile.md](new-profile.md) |

`DISCORD_ALLOWED_CHANNELS` in `~/.hermes/.env` keeps the bot out of every channel you don't list. Anyone who can write to the
admin assistant can change the whole machine: treat that channel like a shell.

## 3. Connect each channel to its agent

In the agent's `.env`: `DISCORD_FREE_RESPONSE_CHANNELS=<channel id>` (no mention needed there), `DISCORD_REQUIRE_MENTION=false`
and `DISCORD_HOME_CHANNEL=<channel id>`. Then one route per channel in the main `~/.hermes/config.yaml`:

```yaml
gateway:
  profile_routes:
    - {name: acme-channel, platform: discord, guild_id: "<server id>", chat_id: "<channel id>", profile: acme}
    - {name: acme-dev-channel, platform: discord, guild_id: "<server id>", chat_id: "<channel id>", profile: acme-dev}
```

Quote the IDs. Restart with `hermes-restart-idle` and write "hello, who are you?" in each channel. A channel without a route
is answered by the default profile, the admin: keep it off your allowed channels, or route it.

## 4. What posts by itself

None of these use a model except the evening update. Tools without a command in `~/.local/bin` need the link once, as shown.

| Post | Where | How often |
|---|---|---|
| Alerts, failed jobs, self-check | `#assistant` | when something is wrong (set by `ADMIN_DELIVER`) |
| [GitHub activity](#github-activity) | a thread in the team channel | every 5 minutes, only news |
| [CI activity](#ci-activity) | a thread in the team channel | every 2 minutes, only news |
| [Board activity](#board-activity) | a thread in the team channel | every 2 minutes, only news |
| [Personal inbox](#personal-inbox) | `#inbox`, one post per person | 09:30, and when something new waits on them |
| Evening update | the team channel | daily, see [team-jobs.md](../setup/examples/roles/team-jobs.md) |
| Releases | the team channel | when a release is out, see [release-announce](../tools/release-announce/README.md) |
| Account usage | `#assistant` | every few hours, see [models-and-quota.md](models-and-quota.md) |

### GitHub activity

Shows issues, pull requests, approvals, comments and releases, so nobody has to open GitHub to see what the agents did.
Pushes, labels and inline review comments are left out, and it mentions nobody. It needs `gh` working for the repository
([github.md](github.md)) and the sealed bot token.

1. In the team channel, create a public thread named `github-activity` and copy its ID (right-click, Copy Thread ID).
2. Configure it. `agents` are the GitHub logins of your agents: their comments show only the first line.
   ```bash
   ln -s ~/agents/src/github-activity/github-activity ~/.local/bin/
   mkdir -p ~/agents/github-activity
   cat > ~/agents/github-activity/config.json <<'JSON'
   {"repos": ["<org/repo>"], "thread": "<thread id>", "agents": ["<agents' GitHub login>"]}
   JSON
   github-activity --init     # start from now, without posting old activity
   ```
3. Add it to `crontab -e`:
   `*/5 * * * * $HOME/.local/bin/github-activity >> $HOME/.local/state/github-activity.log 2>&1`
4. Open an issue and comment on it. Both show up within about 10 minutes; GitHub's event feed runs a little behind its website.

One thread can follow several repositories. To give a project its own thread, add `"threads": {"<org/repo>": "<thread id>"}`. The daily self-check reports the feed when it keeps failing.

### CI activity

Shows every pipeline when it starts and when it ends: GitHub Actions on any runner (GitHub's, Blacksmith, your own),
checks other services put on a branch (such as Cloudflare builds), and the checks agents run on the machine itself.
Pipelines of one pull request with the same result share a line. It keeps CI failures out of `#assistant`.

1. In the team channel, create a public thread named `ci-activity` and copy its ID.
2. Add a `ci` block to `~/agents/github-activity/config.json`; `branches` and `local` are optional:
   ```json
   "ci": {"channel": "<thread id>", "repos": ["<org/repo>"], "branches": {"<org/repo>": ["<deploy branch>"]},
          "local": "local-checks|precheck"}
   ```
   With several projects, `"threads": {"<org/repo>": "<thread id>"}` inside `ci` gives a project its own thread.
3. Run `github-activity ci` once (it only remembers the current position), then add to `crontab -e`:
   `*/2 * * * * $HOME/.local/bin/github-activity ci >> $HOME/.local/state/ci-activity.log 2>&1`
4. Set `"ci_feed": true` in `~/agents/attention/config.json`, so `attention` stops posting CI failures to `#assistant`.

### Board activity

One line per change on the Kanban board. Create a second thread, then:
```bash
mkdir -p ~/agents/kanban-feed
echo '{"thread": "<thread id>", "prefix": ""}' > ~/agents/kanban-feed/config.json   # prefix "acme" = only that team's cards
cd <kit> && setup/install.sh --steps jobs     # creates the job now that the config exists
```
With several projects, make the config a list with one `{"thread": …, "prefix": …}` per project.
On a busy team this is a lot of lines. Skip it if people already use the GitHub board.

### A new project's threads

Every development project gets the same three threads under its main channel. One command creates them and adds the settings;
the last word is how the names of the project's agents start:
```bash
github-activity add <org/repo> <channel id> <prefix>
```
Until then a repository cloned under `~/work` that your GitHub login can push to still has its pipelines posted, to the
default `ci-activity` thread. The daily self-check names projects without threads; list the ones agents don't develop under
`"no_threads"` in `~/agents/github-activity/config.json`.

### Personal inbox

Questions to people get lost in threads. The inbox gives each person one post that lists only what waits on them, oldest first,
with the question and the link.

1. Tell `pending-human` which repository and server belong to the team: `~/agents/pending-human/config.json` with
   `{"<project>": ["<org/repo>", "<server id>"]}`.
2. Write `~/agents/inbox/config.json`. `aliases` are the names agents use for that person; `default` gets questions that name
   nobody.
   ```json
   {"guild": "<server id>", "category": "<category id>", "forum": null, "profile": "<project>", "default": "sam",
    "reask_hours": 6,
    "people": [{"key": "sam", "name": "Sam", "discord": "<user id>", "aliases": ["Sam"], "github": ["<login>"], "post": null}]}
   ```
3. Create the forum and check the result before anything is posted:
   ```bash
   ln -s ~/agents/src/inbox/inbox ~/.local/bin/
   inbox setup && inbox show
   ```
4. Schedule it. Hermes runs scheduled scripts only from `~/.hermes/scripts`:
   ```bash
   for c in digest new; do
     printf '#!/bin/sh\nexec /usr/bin/python3 "$HOME/agents/src/inbox/inbox" %s\n' $c > ~/.hermes/scripts/inbox-$c.sh
     chmod 755 ~/.hermes/scripts/inbox-$c.sh
   done
   hermes cron create "30 9 * * *" --name "inbox digest" --deliver local --script inbox-digest.sh --no-agent
   hermes cron create "*/10 * * * *" --name "inbox new" --deliver local --script inbox-new.sh --no-agent
   ```

It works because agents write what they wait for in one form: "waiting on <person> for <what>" (shared rule 59).

## 5. House rules for messages

The shared rules already tell agents most of this (`28-messages.md`), and `discord-send` refuses messages that break it:

- A message that needs an answer starts with one plain question and why it matters. Everything else goes below, or in a document.
- Tag only the person who must act. The whole server is only for news everyone needs now.
- To talk to a person in an agent's channel, start the message with their name tag: the agent then stays out of it.
- `quota`, `pause` and `resume` are answered without a model. `pause` in a team channel stops that team's background work.

## 6. Talking to an agent in a voice channel

Built into Hermes, no plugin needed. Speech is recognised on your own machine; the spoken reply uses Microsoft's free Edge
voices, so the reply text is sent to Microsoft.

1. Join a voice channel yourself.
2. In the text channel (or thread) of the agent you want, send `/voice join`. That channel decides which agent answers, and
   the call continues its conversation.
3. Speak, then pause for about 1.5 seconds. What you said and the reply also appear in the text channel.
4. `/voice leave` ends the call. The bot also leaves by itself after 5 quiet minutes
   (`discord.voice_channel_inactivity_timeout_seconds`).

- One bot can be in one voice channel per server, so only one agent per server is on a call. `/voice join` in another
  agent's channel moves the call to that agent.
- Only people who may use the bot are heard. If `group_user_allowed_commands` limits slash commands, only admins can start
  a call unless `voice` is on that list.
- The machine needs `libopus0`, and Hermes needs the `edge-tts` and `stt-whisper` extras (`setup/install.sh --steps
  third-party` installs both extras). Without them the bot joins but stays silent.

## Troubleshooting

| What you see | Usual cause |
|---|---|
| The bot is online but ignores you | You are not on the allow list, or the channel is not in `DISCORD_ALLOWED_CHANNELS` |
| It answers only when mentioned | The channel is missing in that agent's `DISCORD_FREE_RESPONSE_CHANNELS` |
| The wrong agent answers | No route for the channel, or an ID without quotes |
| It sees empty messages, or doesn't connect | **Message Content Intent** is off |
| A feed posts nothing | Run it by hand: it prints the reason. Often the bot can't see the thread, or `gh` has no access to the repository |
| The same alert keeps coming | Ask the admin assistant to fix its cause; don't mute the channel |
