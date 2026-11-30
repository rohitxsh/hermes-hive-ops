#!/usr/bin/python3
"""Local Hermes patch (2026-11-01, the owner: "if a message starts with an @mention of someone else, Hermes ignores it, on
all VMs and all channels/agents"): people can talk to each other in an agent's channel or thread without the agent
answering. Hermes's own DISCORD_IGNORE_NO_MENTION doesn't cover this here, because it skips free-response channels and
bot threads, which is every agent channel on these VMs.

The gate drops a server-channel message that is for someone else, not the agent:
- its text starts with a user mention that isn't the bot, a role mention that isn't one of the bot's roles, or
  @everyone/@here (also when nothing follows the mention);
- v3 (2026-11-30): it shares files and mentions or replies to a person, and doesn't mention the bot. A teammate
  sharing a file with someone (often as a Discord reply, which shows as an @mention) used to start the agent.
Any other message, including a reply to a person without files, is handled as before. DMs are untouched.
Idempotent; upgrades an earlier version in place; `--check` only reports; `--test` runs the self-test with the runtime
venv python (~/.hermes/installs/*/environments/*/venv/bin/python). Lives in ~/agents/src/hermes-local-patches/; re-run
after `hermes update` if the self-check says it's missing, then restart the gateway when idle. ops-core's
pre_gateway_dispatch carries the same logic as a fallback."""
import re
import shutil
import sys
from pathlib import Path

F = Path.home() / ".hermes/hermes-agent/plugins/platforms/discord/adapter.py"
TAG = ".bak-2026-11-01-leadmention"
MARK = "local patch (2026-11-01): leading mention of someone else"
MARK3 = "local patch v3 (2026-11-30): leading mention, or files shared with a person"
ADMISSION = (
    "        raw_self_mention = self._self_is_explicitly_mentioned(message)\n",
    f"        # {MARK}: the message is for that person, not the agent\n"
    "        if not isinstance(message.channel, discord.DMChannel) and self._leads_with_other_mention(message):\n"
    "            logger.debug(\"[%s] admission: dropping message %s — starts with a mention of someone else\",\n"
    "                         self.name, getattr(message, \"id\", \"?\"))\n"
    "            return False, False\n"
    "        raw_self_mention = self._self_is_explicitly_mentioned(message)\n")
METHOD = '''    def _leads_with_other_mention(self, message: Any) -> bool:
        """''' + MARK3 + '''. True when the text starts with @everyone/@here or a mention
        of someone else (also a bare mention), or the message shares files and mentions or replies to a person, not the bot."""
        if not self._client or not self._client.user:
            return False
        text = (getattr(message, "content", "") or "").lstrip(" \\t\\r\\n\\u200b\\u200c\\u200d\\ufeff")
        me_id = str(self._client.user.id)
        guild_me = getattr(getattr(message, "guild", None), "me", None)
        my_roles = {str(r.id) for r in getattr(guild_me, "roles", None) or []}
        if text.startswith(("@everyone", "@here")):
            return True
        m = re.match(r"<@([!&]?)(\\d+)>", text)
        if m:
            return m.group(2) not in my_roles if m.group(1) == "&" else m.group(2) != me_id
        if not getattr(message, "attachments", None):
            return False
        if re.search(r"<@!?%s>" % re.escape(me_id), text) or any(f"<@&{r}>" in text for r in my_roles):
            return False
        people = set(re.findall(r"<@!?(\\d+)>", text))
        people |= {str(u.id) for u in getattr(message, "mentions", None) or [] if not getattr(u, "bot", False)}
        ra = getattr(getattr(getattr(message, "reference", None), "resolved", None), "author", None)
        if ra is not None and not getattr(ra, "bot", False):
            people.add(str(ra.id))
        people -= {me_id, str(getattr(getattr(message, "author", None), "id", ""))}
        return bool(people)

'''
ANCHOR = "    def _self_is_explicitly_mentioned(self, message: Any) -> bool:\n"
OLD_METHOD = re.compile(r"    def _leads_with_other_mention\(self, message: Any\) -> bool:\n.*?(?=" + re.escape(ANCHOR) + ")", re.S)


def patched(s):
    if MARK3 in s:
        return s
    if MARK in s:                                   # an earlier version: swap the method, keep the admission hook
        assert len(OLD_METHOD.findall(s)) == 1, "earlier method not found once; patch by hand"
        return OLD_METHOD.sub(lambda _: METHOD, s)
    for a, b in (ADMISSION, (ANCHOR, METHOD + ANCHOR)):
        assert s.count(a) == 1, ("anchor not found once; upstream changed, patch by hand", a[:60])
        s = s.replace(a, b)
    return s


def selftest():
    sys.path.insert(0, str(Path.home() / ".hermes/hermes-agent"))
    from types import SimpleNamespace as N
    from plugins.platforms.discord import adapter as A
    fn = next(getattr(c, "_leads_with_other_mention") for c in vars(A).values()
              if isinstance(c, type) and hasattr(c, "_leads_with_other_mention"))
    me = N(_client=N(user=N(id=111)))
    guild = N(me=N(roles=[N(id=555)]))
    person, bot, file = N(id=222, bot=False), N(id=111, bot=True), [N(filename="a.pdf")]

    def msg(text, files=(), reply_to=None, mentions=()):
        return N(content=text, guild=guild, author=N(id=1, bot=False), attachments=list(files), mentions=list(mentions),
                 reference=N(resolved=N(author=reply_to)) if reply_to is not None else None)
    cases = [
        (msg("<@222> can you check this"), True), (msg("  <@!222> hi"), True), (msg("<@222>"), True),
        (msg("​<@222>"), True), (msg("<@&999> team, look"), True), (msg("@everyone heads up"), True),
        (msg("@here quick one"), True), (msg("<@111> what's pending?"), False), (msg("<@!111> hi"), False),
        (msg("<@&555> do this"), False), (msg("hey <@222> look"), False), (msg("what's pending?"), False), (msg(""), False),
        (msg("Yes", reply_to=person), False),                             # a text reply to a person: as before
        (msg("", file, reply_to=person), True),                           # a file shared as a reply to a person
        (msg("here you go <@222>", file), True),                          # a file with a person mentioned
        (msg("", file, mentions=[person]), True),
        (msg("", file), False), (msg("use this", file), False),          # a file for the agent
        (msg("", file, reply_to=bot), False),                             # a file in reply to the bot
        (msg("<@111> and <@222>, see this", file), False),                # the bot is mentioned too
    ]
    for i, (m, want) in enumerate(cases):
        got = fn(me, m)
        assert got == want, (i, m.content, got, want)
    src = F.read_text(encoding="utf-8")
    assert src.index(MARK + ": the message is for that person") < src.index("raw_self_mention = self._self_is_explicitly_mentioned(message)\n        if not isinstance(message.channel, discord.DMChannel) and (")
    print("selftest ok", len(cases), "cases")


s = F.read_text(encoding="utf-8")
if "--check" in sys.argv:
    print("ok" if MARK3 in s else "missing")
    sys.exit(0 if MARK3 in s else 1)
if "--test" in sys.argv:
    selftest()
    sys.exit(0)
new = patched(s)
if new != s:
    compile(new, str(F), "exec")
    tag = TAG if MARK not in s else ".bak-2026-11-30-leadmention-pre-v3"
    if not Path(str(F) + tag).exists():
        shutil.copy2(F, str(F) + tag)
    F.write_text(new, encoding="utf-8")
    print("patched", F)
print("ok")
