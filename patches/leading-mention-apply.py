#!/usr/bin/python3
"""Local Hermes patch (2026-11-01, the owner: "if a message starts with an @mention of someone else, Hermes ignores it, on
all VMs and all channels/agents"): people can talk to each other in an agent's channel or thread without the agent
answering. Hermes's own DISCORD_IGNORE_NO_MENTION doesn't cover this here, because it skips free-response channels and
bot threads, which is every agent channel on these VMs.

The gate drops a server-channel message that is for other people, not the agent:
- its text starts with a user mention that isn't the bot, a role mention that isn't one of the bot's roles, or
  @everyone/@here (also when nothing follows the mention);
- v2 (2026-11-30): it is a Discord reply to another person's message; or its author is in a people-to-people exchange
  that started in this channel or thread within the last 15 minutes (someone mentioned them, or they were replied to).
  A mention of someone else used to be dropped, and then the answer ("Yes", "Ok") started the agent.
A message that mentions the bot (or one of its roles) anywhere is always for the agent and ends the exchange. DMs are
untouched. Idempotent; upgrades a v1-patched file in place; `--check` only reports; `--test` runs the self-test with
Hermes's python. Lives in ~/agents/src/hermes-local-patches/; re-run after `hermes update` if the self-check says it's
missing, then restart the gateway when idle. ops-core's pre_gateway_dispatch carries the same logic as a fallback."""
import re
import shutil
import sys
from pathlib import Path

F = Path.home() / ".hermes/hermes-agent/plugins/platforms/discord/adapter.py"
TAG = ".bak-2026-11-01-leadmention"
MARK = "local patch (2026-11-01): leading mention of someone else"
MARK2 = "local patch v2 (2026-11-30): messages for other people"
ADMISSION = (
    "        raw_self_mention = self._self_is_explicitly_mentioned(message)\n",
    f"        # {MARK}: the message is for that person, not the agent\n"
    "        if not isinstance(message.channel, discord.DMChannel) and self._leads_with_other_mention(message):\n"
    "            logger.debug(\"[%s] admission: dropping message %s — starts with a mention of someone else\",\n"
    "                         self.name, getattr(message, \"id\", \"?\"))\n"
    "            return False, False\n"
    "        raw_self_mention = self._self_is_explicitly_mentioned(message)\n")
METHOD = '''    def _leads_with_other_mention(self, message: Any) -> bool:
        """''' + MARK2 + '''. True when the message is for other people: it starts with
        @everyone/@here or a mention of someone else, it replies to a person, or its author is in a people-to-people
        exchange in this channel from the last 15 minutes. A mention of the bot anywhere is for the agent."""
        import time as _time
        if not self._client or not self._client.user:
            return False
        text = (getattr(message, "content", "") or "").lstrip(" \\t\\r\\n\\u200b\\u200c\\u200d\\ufeff")
        me_id = str(self._client.user.id)
        guild_me = getattr(getattr(message, "guild", None), "me", None)
        my_roles = {str(r.id) for r in getattr(guild_me, "roles", None) or []}
        chan = str(getattr(getattr(message, "channel", None), "id", ""))
        author = str(getattr(getattr(message, "author", None), "id", ""))
        talk = self.__dict__.setdefault("_human_talk", {})
        now = _time.monotonic()
        if re.search(r"<@!?%s>" % re.escape(me_id), text) or any(f"<@&{r}>" in text for r in my_roles):
            talk.pop(chan, None)
            return False
        m = re.match(r"<@([!&]?)(\\d+)>", text)
        if text.startswith(("@everyone", "@here")) or (
                m and (m.group(2) not in my_roles if m.group(1) == "&" else m.group(2) != me_id)):
            people = {author} | set(re.findall(r"<@!?(\\d+)>", text))
        else:
            ref = getattr(getattr(message, "reference", None), "resolved", None)
            ra = getattr(ref, "author", None)
            people = {author, str(ra.id)} if ra is not None and not getattr(ra, "bot", False) and str(ra.id) != author else None
        prev = talk.get(chan)
        live = prev[0] if prev and now < prev[1] else set()
        if people is None and author in live:
            people = set()
        if people is None:
            return False
        talk[chan] = (live | people, now + 900)
        return True

'''
ANCHOR = "    def _self_is_explicitly_mentioned(self, message: Any) -> bool:\n"
V1_METHOD = re.compile(r"    def _leads_with_other_mention\(self, message: Any\) -> bool:\n.*?(?=" + re.escape(ANCHOR) + ")", re.S)


def patched(s):
    if MARK2 in s:
        return s
    if MARK in s:                                   # v1 applied: swap the method, keep the admission hook
        assert len(V1_METHOD.findall(s)) == 1, "v1 method not found once; patch by hand"
        return V1_METHOD.sub(lambda _: METHOD, s)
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
    guild = N(me=N(roles=[N(id=555)]))
    human = lambda i: N(id=i, bot=False)

    def msg(text, author=1, chan=10, reply_to=None):
        ref = N(resolved=N(author=reply_to)) if reply_to is not None else None
        return N(content=text, guild=guild, channel=N(id=chan), author=human(author), reference=ref)

    def fresh():
        return N(_client=N(user=N(id=111)))
    cases = {
        "<@222> can you check this": True, "  <@!222> hi": True, "<@222>": True, "​<@222>": True,
        "<@&999> team, look": True, "@everyone heads up": True, "@here quick one": True,
        "<@111> what's pending?": False, "<@!111> hi": False, "<@&555> do this": False,
        "hey <@222> look": False, "what's pending?": False, "": False,
    }
    for text, want in cases.items():
        got = fn(fresh(), msg(text))
        assert got == want, (text, got, want)
    s = fresh()                                                  # "@Alex" then their "Yes": both for people
    assert fn(s, msg("<@222>", author=1)) and fn(s, msg("Yes", author=222))
    assert fn(s, msg("ok, thanks", author=1))                     # the other side of the exchange too
    assert not fn(s, msg("what's pending?", author=333))         # someone else, not in the exchange
    assert not fn(s, msg("<@111> now you: what's pending?", author=222))   # mentioning the bot ends it
    assert not fn(s, msg("and the PR?", author=222))
    assert fn(s, msg("Ok.", author=222, chan=11, reply_to=human(1)))      # a reply to a person
    assert not fn(s, msg("thanks", author=222, chan=12, reply_to=N(id=111, bot=True)))   # a reply to the bot
    assert not fn(s, msg("Yes", author=222, chan=13))            # no exchange in that channel
    s._human_talk["10"] = ({"1", "222"}, 0)                      # an expired exchange
    assert not fn(s, msg("Yes", author=222))
    src = F.read_text(encoding="utf-8")
    assert src.index(MARK + ": the message is for that person") < src.index("raw_self_mention = self._self_is_explicitly_mentioned(message)\n        if not isinstance(message.channel, discord.DMChannel) and (")
    print("selftest ok", len(cases) + 10, "cases")


s = F.read_text(encoding="utf-8")
if "--check" in sys.argv:
    print("ok" if MARK2 in s else "missing")
    sys.exit(0 if MARK2 in s else 1)
if "--test" in sys.argv:
    selftest()
    sys.exit(0)
new = patched(s)
if new != s:
    compile(new, str(F), "exec")
    tag = TAG if MARK not in s else ".bak-2026-11-30-leadmention-v1"
    if not Path(str(F) + tag).exists():
        shutil.copy2(F, str(F) + tag)
    F.write_text(new, encoding="utf-8")
    print("patched", F)
print("ok")
