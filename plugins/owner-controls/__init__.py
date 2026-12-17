"""owner-controls: keywords the owner can send in any chat, answered without a model call.

  quota   account usage (the same report the usage job posts every 3 hours) and any background pauses.
  pause   stops the background work of the agent's team right away: the default profile (the assistant) covers every
          agent, any other profile its team (acme-pm pauses acme and every acme-* profile; notes only itself).
          Gracefully: scheduled agent jobs pause, Kanban stops starting the team's cards and new background coding runs
          are refused (quota-status --gate); work already running finishes its current step. Chats keep working.
  resume  restarts it (from the assistant: every pause).

The words work as /quota, /pausework and /resumework too (Hermes's own /pause and /resume are a different thing:
an emergency stop of all new work, chats included, and opening old sessions). Only user IDs listed in
~/agents/owner-ids (one per line) can use them; for anyone else the words go to the agent as usual.
The pause lives in ~/.hermes/owner-pause.json; the quota guard (every 5 minutes) keeps it in force, and
`quota-status --gate` says paused for the team's background runs.
"""
import os
import subprocess
import sys

HOME = os.path.expanduser("~")
QUOTA_DIR = os.path.join(HOME, "agents", "src", "quota")
OWNER_IDS = os.path.join(HOME, "agents", "owner-ids")
WORDS = {"quota": "/quota", "pause": "/pausework", "resume": "/resumework"}


def _q():
    if QUOTA_DIR not in sys.path:
        sys.path.insert(0, QUOTA_DIR)
    import quota_lib
    return quota_lib


def _owners(path=OWNER_IDS):
    try:
        with open(path) as fh:
            return {ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")}
    except OSError:
        return set()  # no list: nobody can use the keywords (fail closed)


def _is_owner(source, owners=None):
    owners = _owners() if owners is None else owners
    return bool(source) and not getattr(source, "is_bot", False) and str(getattr(source, "user_id", "") or "") in owners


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


def pause(profile):
    q = _q()
    team = q.team(profile)
    names = [n for n, _ in q.profiles()]
    members = _members(team, names)
    q.set_owner_pause(team, True, by=profile)
    ok, err = _guard()
    msg = (f"⏸ Background work paused for {_label(team)}: {_jobs_paused(q, members)} scheduled jobs paused and no new "
           "cards or coding runs start. Work already running finishes its current step, then stops. "
           "Chats still work. Send resume to restart.")
    return msg if ok else msg + f"\n⚠ The quota guard did not finish ({err}); it applies the pause on its next run."


def resume(profile):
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
        text += "\n- **Background work paused (owner):** " + ", ".join(
            _label(t) + (f" since {q.local_time(p['since'])}" if p.get("since") else "") for t, p in sorted(pauses.items()))
    return text


def _guarded(fn):
    def handler(raw_args="", source=None, **_kw):
        if not _is_owner(source):
            return "Only the owner can use this."
        return fn(_profile(source)) if fn in (pause, resume) else fn()
    return handler


def _rewrite(event=None, **_kwargs):
    """A message that is only one of the words, from the owner, becomes its command (answered without a model call)."""
    text = (getattr(event, "text", "") or "").strip().lower().rstrip(".!")
    if text in WORDS and _is_owner(getattr(event, "source", None)):
        return {"action": "rewrite", "text": WORDS[text]}
    return None


def register(ctx):
    ctx.register_command("quota", _guarded(quota), description="Account usage and limits (owner only, no model call)")
    ctx.register_command("pausework", _guarded(pause),
                         description="Pause this team's background work; chats still work (owner only)")
    ctx.register_command("resumework", _guarded(resume), description="Restart this team's background work (owner only)")
    ctx.register_hook("pre_gateway_dispatch", _rewrite)


def selftest():
    import tempfile
    d = tempfile.mkdtemp()
    __import__("atexit").register(__import__("shutil").rmtree, d, True)
    ids = os.path.join(d, "ids")
    open(ids, "w").write("# owner\n42\n")
    owners = _owners(ids)
    src = lambda uid, bot=False, profile=None: type("S", (), {"user_id": uid, "is_bot": bot, "profile": profile})()
    assert owners == {"42"} and _owners(os.path.join(d, "missing")) == set()
    assert _is_owner(src("42"), owners) and not _is_owner(src("7"), owners) and not _is_owner(src("42", True), owners)
    assert not _is_owner(None, owners)
    names = ["default", "acme", "acme-dev", "acme-qa", "tools", "notes"]
    assert _members("acme", names) == ["acme", "acme-dev", "acme-qa"] and _members("*", names) == names
    assert _profile(src("42", profile="acme")) == "acme" and _profile(src("42")) == "default"
    real = _owners
    try:
        globals()["_owners"] = lambda path=OWNER_IDS: {"42"}
        ev = lambda t, uid="42": type("E", (), {"text": t, "source": src(uid)})()
        assert _rewrite(ev(" Pause ")) == {"action": "rewrite", "text": "/pausework"}
        assert _rewrite(ev("resume!")) == {"action": "rewrite", "text": "/resumework"}
        assert _rewrite(ev("quota")) == {"action": "rewrite", "text": "/quota"}
        assert _rewrite(ev("pause", uid="7")) is None and _rewrite(ev("pause the build")) is None
        assert _guarded(pause)(source=src("7")) == "Only the owner can use this."
    finally:
        globals()["_owners"] = real
    print("owner-controls selftest ok")


if __name__ == "__main__":
    selftest()
