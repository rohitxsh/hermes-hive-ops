"""owner-controls: keywords anyone allowed to talk to the agents can send in any chat, answered without a model call.

  quota   account usage (the same report the usage job posts every 3 hours) and any background pauses.
  pause   stops the background work of the agent's team right away: the default profile (the assistant) covers every
          agent, any other profile its team (acme-pm pauses acme and every acme-* profile; notes only itself).
          Gracefully: scheduled agent jobs pause, Kanban stops starting the team's cards and new background coding runs
          are refused (quota-status --gate); work already running finishes its current step. Chats keep working.
  resume  restarts it (from the assistant: every pause).

The words work as /quota, /pausework and /resumework too (Hermes's own /pause and /resume are a different thing:
an emergency stop of all new work, chats included, and opening old sessions). Any person the gateway lets in can use
them; messages from bots, including the other agents, never trigger them.
The pause lives in ~/.hermes/owner-pause.json; the quota guard (every 5 minutes) keeps it in force, and
`quota-status --gate` says paused for the team's background runs.
"""
import os
import subprocess
import sys

HOME = os.path.expanduser("~")
QUOTA_DIR = os.path.join(HOME, "agents", "src", "quota")
WORDS = {"quota": "/quota", "pause": "/pausework", "resume": "/resumework"}


def _q():
    if QUOTA_DIR not in sys.path:
        sys.path.insert(0, QUOTA_DIR)
    import quota_lib
    return quota_lib


def _is_person(source):
    """A person's message (the gateway has already checked they may talk to the agent); never a bot or another agent."""
    return bool(source) and not getattr(source, "is_bot", False)


def _who(source):
    return str(getattr(source, "user_name", "") or getattr(source, "user_id", "") or "someone")


def _profile(source):
    return getattr(source, "profile", None) or "default"


def _members(team, names):
    return list(names) if team == "*" else [n for n in names if n.split("-")[0] == team]


def _label(team):
    return "every agent" if team == "*" else f"team {team}"


def _guard():
    r = subprocess.run([sys.executable if os.path.basename(sys.executable).startswith("python") else "python3",
                        os.path.join(QUOTA_DIR, "quota-guard.py")], capture_output=True, text=True, timeout=600)
    return r.returncode == 0, (r.stderr or "").strip()[-300:]


def _jobs_paused(q, members):
    return sum(1 for j in q.load_gov_state()["paused"].values() if j.get("profile") in members)


def pause(profile, who=""):
    q = _q()
    team = q.team(profile)
    names = [n for n, _ in q.profiles()]
    members = _members(team, names)
    q.set_owner_pause(team, True, by=f"{who} via {profile}" if who else profile)
    ok, err = _guard()
    msg = (f"⏸ Background work paused for {_label(team)}: {_jobs_paused(q, members)} scheduled jobs paused and no new "
           "cards or coding runs start. Work already running finishes its current step, then stops. "
           "Chats still work. Send resume to restart.")
    return msg if ok else msg + f"\n⚠ The quota guard did not finish ({err}); it applies the pause on its next run."


def resume(profile, who=""):
    q = _q()
    team = q.team(profile)
    before = q.owner_pauses()
    if not before:
        return "Nothing is paused."
    if team != "*" and team not in before:
        return ("Every agent's background work is paused from the assistant: send resume there." if "*" in before
                else f"{_label(team).capitalize()} is not paused.")
    q.set_owner_pause(team, False)
    ok, err = _guard()
    left = q.owner_pauses()
    msg = f"▶ Background work restarted for {_label(team)}: scheduled jobs resumed and cards start again (as quota allows)."
    if left:
        msg += " Still paused: " + ", ".join(_label(t) for t in sorted(left)) + "."
    return msg if ok else msg + f"\n⚠ The quota guard did not finish ({err}); it restarts the work on its next run."


def quota():
    q = _q()
    r = subprocess.run([os.path.join(QUOTA_DIR, "usage-report")], capture_output=True, text=True, timeout=180)
    text = (r.stdout or "").strip()
    if text.startswith("@"):
        text = text.split(" ", 1)[1] if " " in text else ""
    if not text:
        text = "Usage report failed: " + ((r.stderr or "").strip()[-300:] or f"exit {r.returncode}")
    pauses = q.owner_pauses()
    if pauses:
        text += "\n- **Background work paused:** " + ", ".join(
            _label(t) + (f" since {q.local_time(p['since'])}" if p.get("since") else "")
            + (f" (by {p['by'].split(' via ')[0]})" if " via " in p.get("by", "") else "") for t, p in sorted(pauses.items()))
    return text


def _guarded(fn):
    def handler(raw_args="", source=None, **_kw):
        if not _is_person(source):
            return None
        return fn(_profile(source), _who(source)) if fn in (pause, resume) else fn()
    return handler


def _rewrite(event=None, **_kwargs):
    """A message that is only one of the words, from a person, becomes its command (answered without a model call)."""
    text = (getattr(event, "text", "") or "").strip().lower().rstrip(".!")
    if text in WORDS and _is_person(getattr(event, "source", None)):
        return {"action": "rewrite", "text": WORDS[text]}
    return None


def register(ctx):
    ctx.register_command("quota", _guarded(quota), description="Account usage and limits (no model call)")
    ctx.register_command("pausework", _guarded(pause),
                         description="Pause this team's background work; chats still work")
    ctx.register_command("resumework", _guarded(resume), description="Restart this team's background work")
    ctx.register_hook("pre_gateway_dispatch", _rewrite)


def selftest():
    src = lambda uid, bot=False, profile=None: type("S", (), {"user_id": uid, "is_bot": bot, "profile": profile,
                                                               "user_name": "ann"})()
    assert _is_person(src("7")) and not _is_person(src("7", True)) and not _is_person(None)
    assert _who(src("7")) == "ann"
    names = ["default", "acme", "acme-dev", "acme-qa", "tools", "notes"]
    assert _members("acme", names) == ["acme", "acme-dev", "acme-qa"] and _members("*", names) == names
    assert _profile(src("7", profile="acme")) == "acme" and _profile(src("7")) == "default"
    ev = lambda t, bot=False: type("E", (), {"text": t, "source": src("7", bot)})()
    assert _rewrite(ev(" Pause ")) == {"action": "rewrite", "text": "/pausework"}
    assert _rewrite(ev("resume!")) == {"action": "rewrite", "text": "/resumework"}
    assert _rewrite(ev("quota")) == {"action": "rewrite", "text": "/quota"}
    assert _rewrite(ev("pause", bot=True)) is None and _rewrite(ev("pause the build")) is None
    assert _guarded(pause)(source=src("7", True)) is None
    print("owner-controls selftest ok")


if __name__ == "__main__":
    selftest()
