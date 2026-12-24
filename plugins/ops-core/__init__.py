"""ops-core: the ops kit's orchestration plugin. Step 1: shared SOUL rules kept in one place.

Rule files (*.md) come from this plugin's rules/ folder (generic) and ~/agents/rules/ (this machine's own; a local file
with the same name replaces the plugin's). Each starts with front matter naming the profiles it applies to:

    ---
    profiles: *            (fnmatch patterns on profile names, space-separated; "default" is ~/.hermes itself;
                            @pm = a team lead, i.e. a profile X with an X-dev sibling; @team = a lead and its X-* profiles;
                            @coding = *-dev *-qa *-devops *-architect plus the names in ~/agents/rules/coding-profiles)
    exclude: random        (optional)
    ---
    - the rule text, as SOUL bullets

`hermes ops-rules apply` writes the matching rules, in file-name order, into one managed block at the end of each
SOUL.md (between BEGIN and END), replacing the block when the rules change and removing it when none match.
`hermes ops-rules check` lists SOULs that are out of date (exit 1); `show <profile>` prints a profile's block.
Plugin system prompt sections can't carry these (Hermes caps them at 4,000 characters each, 8,000 in all), so the
rules live in SOUL.md like the rest of each profile's instructions. In the gateway the plugin checks once at start
and applies the rules to any out-of-date SOUL (a warning only if that apply fails).
Selftest:  python3 __init__.py --selftest
"""
from __future__ import annotations

import argparse
import filecmp
import fnmatch
import glob
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time

BEGIN = "<!-- ops-rules:begin: managed by the ops-core plugin; edit the rule files and run `hermes ops-rules apply` -->"
END = "<!-- ops-rules:end -->"
HEADING = "## Shared rules"
log = logging.getLogger(__name__)


def _root() -> str:
    return os.environ.get("OPS_RULES_ROOT") or os.path.expanduser("~/.hermes")


def _rule_dirs() -> list[str]:
    local = os.environ.get("OPS_RULES_LOCAL") or os.path.expanduser("~/agents/rules")
    return [os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules"), local]


def parse(text: str) -> tuple[dict, str]:
    meta, body = {}, text
    if text.startswith("---\n") and "\n---\n" in text[4:]:
        head, body = text[4:].split("\n---\n", 1)
        for line in head.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    return meta, body.strip()


def load_rules(dirs=None) -> list[tuple[str, dict, str]]:
    files = {}
    for d in dirs or _rule_dirs():
        for f in glob.glob(os.path.join(d, "*.md")):
            files[os.path.basename(f)] = f          # a later dir (local) replaces the plugin's file of that name
    out = []
    for name in sorted(files):
        meta, body = parse(open(files[name], encoding="utf-8").read())
        if body:
            out.append((name, meta, body))
    return out


def leads(root: str | None = None) -> set[str]:
    """Team leads (PMs): profiles X that have an X-dev sibling."""
    d = os.path.join(root or _root(), "profiles")
    names = set(os.listdir(d)) if os.path.isdir(d) else set()
    return {n for n in names if f"{n}-dev" in names}


CODING_ROLES = ("*-dev", "*-qa", "*-devops", "*-architect")


def coders(dirs=None) -> set[str]:
    """Coding profiles outside the X-<role> naming (a solo coding agent), listed in <local rules>/coding-profiles."""
    try:
        return set(open(os.path.join((dirs or _rule_dirs())[-1], "coding-profiles"), encoding="utf-8").read().split())
    except OSError:
        return set()


def _match(profile: str, pat: str, pms: set[str], extra: set[str] = frozenset()) -> bool:
    if pat == "@coding":
        return profile in extra or any(fnmatch.fnmatch(profile, r) for r in CODING_ROLES)
    if pat == "@pm":
        return profile in pms
    if pat == "@team":
        return profile in pms or any(profile.startswith(l + "-") for l in pms)
    return fnmatch.fnmatch(profile, pat)


def applies(meta: dict, profile: str, pms: set[str] = frozenset(), extra: set[str] = frozenset()) -> bool:
    inc = (meta.get("profiles") or "*").split()
    exc = (meta.get("exclude") or "").split()
    return any(_match(profile, p, pms, extra) for p in inc) and not any(_match(profile, p, pms, extra) for p in exc)


def souls(root: str) -> list[tuple[str, str]]:
    found = [("default", os.path.join(root, "SOUL.md"))]
    found += [(os.path.basename(os.path.dirname(p)), p) for p in sorted(glob.glob(os.path.join(root, "profiles", "*", "SOUL.md")))]
    return [(n, p) for n, p in found if os.path.exists(p)]


def block_for(profile: str, rules, pms: set[str] = frozenset(), extra: set[str] = frozenset()) -> str:
    # number marker so "see rule 87" in other rules resolves for the agent reading the SOUL
    bodies = [f"<!-- rule {re.match(r'[0-9]+[a-z]?', name).group(0) if re.match(r'[0-9]', name) else name[:-3]} -->\n{body}"
              for name, meta, body in rules if applies(meta, profile, pms, extra)]
    return "\n".join([BEGIN, HEADING, ""] + bodies + [END]) if bodies else ""


def render(soul: str, block: str) -> str:
    start, end = soul.find(BEGIN), soul.find(END)
    if not block and start == -1:
        return soul                                  # nothing to add or remove: leave the file exactly as it is
    if start != -1 and end > start:
        before, after = soul[:start].rstrip("\n"), soul[end + len(END):].lstrip("\n")
    else:
        before, after = soul.rstrip("\n"), ""
    parts = [x for x in (before, block, after.rstrip("\n")) if x]
    return "\n\n".join(parts) + "\n"


def run(action: str, dry: bool = False, root: str | None = None, dirs=None) -> list[str]:
    """apply / check: the SOULs that were (or would be) changed."""
    rules, changed, pms, extra = load_rules(dirs), [], leads(root), coders(dirs)
    for profile, path in souls(root or _root()):
        soul = open(path, encoding="utf-8").read()
        new = render(soul, block_for(profile, rules, pms, extra))
        if new == soul:
            continue
        changed.append(profile)
        if action == "apply" and not dry:
            shutil.copy2(path, path + ".bak-ops-rules")
            open(path, "w", encoding="utf-8").write(new)
    return changed


def sync_copies(root: str | None = None, src: str | None = None) -> list[str]:
    """Copy the shared plugin's rule files to the profiles' own copies, which are re-applied at gateway start."""
    root = root or _root()
    src = src or os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules")
    if os.path.realpath(src) != os.path.realpath(os.path.join(root, "plugins", "ops-core", "rules")):
        return []                                    # running from a profile's own copy: that one is not the source
    names, done = {n for n in os.listdir(src) if n.endswith(".md")}, []
    for dst in sorted(glob.glob(os.path.join(root, "profiles", "*", "plugins", "ops-core", "rules"))):
        if os.path.realpath(dst) == os.path.realpath(src):
            continue
        old = {n for n in os.listdir(dst) if n.endswith(".md")}
        new = [n for n in names if n not in old
               or not filecmp.cmp(os.path.join(src, n), os.path.join(dst, n), shallow=False)]
        for n in new:
            shutil.copy2(os.path.join(src, n), dst)
        for n in old - names:
            os.remove(os.path.join(dst, n))
        if new or old - names:
            done.append(dst.split(os.sep)[-4])
    return done


def _cli_setup(p):
    p.add_argument("action", choices=["apply", "check", "show"])
    p.add_argument("profile", nargs="?", help="for show")
    p.add_argument("--dry-run", action="store_true")


def _cli(args) -> int:
    if args.action == "show":
        print(block_for(args.profile or "default", load_rules(), leads(), coders()) or "(no rules apply)")
        return 0
    if args.action == "apply" and not args.dry_run and (copies := sync_copies()):
        print(f"synced the rule files of {len(copies)} profile(s): " + ", ".join(copies))
    changed = run(args.action, args.dry_run)
    verb = "would update" if args.action == "check" or args.dry_run else "updated"
    print(f"{verb} {len(changed)} SOUL(s)" + (": " + ", ".join(changed) if changed else ""))
    if args.action == "apply" and not args.dry_run:
        _refresh_sessions(changed)
    return 1 if args.action == "check" and changed else 0


def _refresh_sessions(profiles):
    """Continuing sessions pick up the new SOUL on their next turn (Hermes >= 0.23.0), instead of only after /new."""
    exe = shutil.which("hermes") or os.path.expanduser("~/.local/bin/hermes")
    for p in profiles:
        try:
            r = subprocess.run([exe, *([] if p == "default" else ["-p", p]), "sessions", "refresh-prompts"],
                               capture_output=True, text=True, timeout=120)
            if r.returncode:
                print(f"  {p}: sessions refresh-prompts failed (rc {r.returncode}); sessions keep the old SOUL until /new")
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"  {p}: sessions refresh-prompts not run ({e.__class__.__name__}); sessions keep the old SOUL until /new")


def _check_once():
    """At gateway start, bring stale SOULs up to date: the rule files on disk are the intended state, and a warning here
    only ever meant "a rule rollout and this start overlapped" (one warning per profile on every rollout)."""
    try:
        stale = run("check")
        if not stale:
            return
        try:
            done = run("apply")
            log.info("ops-rules: applied the shared rules to %d SOUL(s) at start (%s)", len(done), ", ".join(done))
        except Exception as e:
            log.warning("ops-rules: %d SOUL(s) out of date with the shared rules (%s) and apply failed (%s); "
                        "run `hermes ops-rules apply`", len(stale), ", ".join(stale), e)
    except Exception as e:  # never break the gateway over a rules check
        log.warning("ops-rules: check failed: %s", e)


# ---- step 2: the kit's own tools as `hermes ops <tool> ...` ------------------------------------------------------------
TOOLS = {"doctor": "kanban-doctor", "pending": "pending-human", "issues": "issues", "attention": "attention",
         "board-sync": "board-sync", "feeds": "feeds", "quota": "quota-status"}


def tool_path(name: str) -> str | None:
    for p in (os.path.expanduser(f"~/.local/bin/{name}"), os.path.expanduser(f"~/agents/src/{name}/{name}")):
        if os.path.exists(p):
            return p
    return None


def _ops_setup(p):
    p.add_argument("tool", choices=sorted(TOOLS), help="; ".join(f"{k} = {v}" for k, v in sorted(TOOLS.items())))
    p.add_argument("args", nargs=argparse.REMAINDER)


def _ops(args) -> int:
    path = tool_path(TOOLS[args.tool])
    if not path:
        print(f"{TOOLS[args.tool]} is not installed on this machine")
        return 1
    return subprocess.run([path, *args.args]).returncode


# ---- step 2: the stuck-card doctor reacts within minutes, not on its half-hourly cron ---------------------------------
POKE_EVERY = 300          # seconds between scans from the dispatcher tick
_poke = {"at": 0.0, "ids": None, "busy": threading.Lock()}


def doctor_job_id(jobs_path: str) -> str | None:
    try:
        d = json.load(open(jobs_path, encoding="utf-8"))
    except (OSError, ValueError):
        return None
    jobs = d.get("jobs", d) if isinstance(d, dict) else d
    return next((j.get("id") for j in jobs if j.get("name") == "kanban doctor" and j.get("enabled", True)), None)


def new_stuck(out: str, last) -> tuple[list[str], bool]:
    """The stuck card ids in kanban-doctor's output, and whether a card appeared that wasn't listed last time."""
    ids = sorted({l.split()[0] for l in out.splitlines() if l.startswith("t_")})
    return ids, last is not None and bool(set(ids) - set(last))


def _doctor_poke():
    if not _poke["busy"].acquire(blocking=False):
        return
    try:
        path = tool_path("kanban-doctor")
        if not path:
            return
        out = subprocess.run([path], capture_output=True, text=True, timeout=240).stdout
        ids, fresh = new_stuck(out, _poke["ids"])
        _poke["ids"] = ids
        jid = fresh and doctor_job_id(os.path.join(_root(), "cron", "jobs.json"))
        if jid:   # the job itself decides what to do; its monitor script keeps unchanged output from costing a model call
            log.info("ops-core: new stuck-looking card(s) %s; running the kanban doctor job now", ids)
            subprocess.Popen([os.path.expanduser("~/.local/bin/hermes"), "cron", "run", jid],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        log.debug("ops-core: doctor poke failed: %s", e)
    finally:
        _poke["busy"].release()


def on_kanban_dispatch_tick(profile_name=None, dry_run=False, **kw):
    if dry_run or profile_name not in (None, "", "default"):   # one poke per machine: the admin profile's dispatcher
        return
    if time.time() - _poke["at"] >= POKE_EVERY:
        _poke["at"] = time.time()
        threading.Thread(target=_doctor_poke, daemon=True).start()


# ---- step 2: a message that starts with @someone else is for that person (replaces a core adapter patch) --------------
def leads_with_other_mention(text: str, bot_id: str, bot_role_ids) -> bool:
    t = (text or "").lstrip()
    if t.startswith(("@everyone", "@here")):
        return True
    m = re.match(r"<@([!&]?)(\d+)>", t)
    if not m:
        return False
    return m.group(2) not in set(bot_role_ids) if m.group(1) == "&" else m.group(2) != str(bot_id)


def for_other_people(msg, bot_id: str, bot_role_ids) -> bool:
    """True when a message is for someone else (same logic as leading-mention patch v3, 2026-11-30): its text starts with
    a mention of someone else (also a bare mention), or it shares files and mentions or replies to a person, not the bot."""
    text = (getattr(msg, "content", "") or "").lstrip(" \t\r\n​‌‍﻿")
    roles = {str(r) for r in bot_role_ids}
    if leads_with_other_mention(text, bot_id, roles):
        return True
    if not getattr(msg, "attachments", None):
        return False
    if re.search(r"<@!?%s>" % re.escape(str(bot_id)), text) or any(f"<@&{r}>" in text for r in roles):
        return False
    people = set(re.findall(r"<@!?(\d+)>", text))
    people |= {str(u.id) for u in getattr(msg, "mentions", None) or [] if not getattr(u, "bot", False)}
    ra = getattr(getattr(getattr(msg, "reference", None), "resolved", None), "author", None)
    if ra is not None and not getattr(ra, "bot", False):
        people.add(str(ra.id))
    people -= {str(bot_id), str(getattr(getattr(msg, "author", None), "id", ""))}
    return bool(people)


# ---- step 2: guests (users in a profile's own allowlist, not admins) only reach that profile's channels ----------------
_policy_cache = {"mtime": None, "value": (set(), [])}


def discord_policy(root: str | None = None):
    """(admin ids from discord.allow_admin_from, gateway.profile_routes) of the root config; cached by mtime."""
    p = os.path.join(root or _root(), "config.yaml")
    try:
        m = os.path.getmtime(p)
        if m != _policy_cache["mtime"]:
            import yaml
            c = yaml.safe_load(open(p, encoding="utf-8")) or {}
            admins = {str(x) for x in ((c.get("discord") or {}).get("allow_admin_from") or [])}
            _policy_cache.update(mtime=m, value=(admins, (c.get("gateway") or {}).get("profile_routes") or []))
    except Exception:
        pass
    return _policy_cache["value"]


def route_profile(chat_id: str, thread_id: str, routes) -> str | None:
    rs = [r for r in routes if r.get("platform", "discord") == "discord" and str(r.get("chat_id")) == str(chat_id)]
    exact = [r for r in rs if thread_id and str(r.get("thread_id") or "") == str(thread_id)]
    plain = [r for r in rs if not r.get("thread_id")]
    return (exact or plain or [{}])[0].get("profile")


def profile_users(profile: str, root: str | None = None) -> set:
    """The profile's own .env allowlist: user ids from DISCORD_ALLOWED_USERS and "role:<id>" for DISCORD_ALLOWED_ROLES."""
    home = root or _root()
    p = os.path.join(home if profile == "default" else os.path.join(home, "profiles", profile), ".env")
    out = set()
    try:
        for line in open(p, encoding="utf-8"):
            for key, prefix in (("DISCORD_ALLOWED_USERS=", ""), ("DISCORD_ALLOWED_ROLES=", "role:")):
                if line.startswith(key):
                    out |= {prefix + x.strip() for x in line.split("=", 1)[1].strip().strip("'\"").split(",") if x.strip()}
    except OSError:
        pass
    return out


def guest_block(author: str, chat_id: str, thread_id: str, is_dm: bool, admins: set, routes, users_of,
                author_roles=()) -> str | None:
    """Why a non-admin's message is dropped, or None. Off when no admins are configured. A guest gets in by user id
    or by holding one of the routed profile's allowed roles."""
    if not admins or author in admins:
        return None
    if is_dm:
        return "direct messages to this bot are for its admins only"
    prof = route_profile(chat_id, thread_id, routes)
    allowed = users_of(prof) if prof else set()
    if not prof or (author not in allowed and not any(f"role:{r}" in allowed for r in author_roles)):
        return "this user is a guest of another channel"
    return None


def pre_gateway_dispatch(event=None, **kw):
    msg = getattr(event, "raw_message", None)
    guild = getattr(msg, "guild", None)          # None for DMs, slash-command interactions and other platforms
    author = getattr(msg, "author", None)
    if author is not None and not getattr(author, "bot", False) and isinstance(getattr(msg, "content", None), str):
        ch = getattr(msg, "channel", None)
        parent = getattr(ch, "parent_id", None)  # set on threads
        admins, routes = discord_policy()
        why = guest_block(str(getattr(author, "id", "")), str(parent or getattr(ch, "id", "")),
                          str(getattr(ch, "id", "")) if parent else "", guild is None, admins, routes, profile_users,
                          {str(getattr(r, "id", "")) for r in getattr(author, "roles", None) or []})
        if why:
            return {"action": "skip", "reason": why}
    me = getattr(guild, "me", None)
    if me is None or not isinstance(getattr(msg, "content", None), str):
        return None
    if for_other_people(msg, str(me.id), {str(r.id) for r in getattr(me, "roles", None) or []}):
        return {"action": "skip", "reason": "for someone else: starts with their mention, or shares files with them"}
    return None


# ---- step 2: each new session's prompt says whether auto mode is on (the auto-mode rule acts on it) --------------------
def auto_mode_line(profile: str, root: str | None = None) -> str:
    if profile in ("", "random"):
        return ""
    home = root or _root()
    d = home if profile == "default" else os.path.join(home, "profiles", profile)
    try:
        st = json.load(open(os.path.join(d, "auto-mode.json"), encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if isinstance(st, dict) and st.get("enabled"):
        return f"Auto mode: ON for this profile (since {str(st.get('since', '?'))[:16]})."
    return "Auto mode: OFF for this profile."


def _auto_mode_section(info) -> str:
    try:
        return auto_mode_line(str(info.get("profile_name") or "default"))
    except Exception:  # a prompt section must never break a session
        return ""


def register(ctx) -> None:
    if hasattr(ctx, "register_system_prompt_section"):   # Hermes >= 0.23.0
        ctx.register_system_prompt_section("ops-core.auto-mode", _auto_mode_section, max_chars=200)
    if hasattr(ctx, "register_redaction_patterns"):   # Supabase tokens, which Hermes's built-in list lacks
        ctx.register_redaction_patterns([r"sbp_[A-Za-z0-9_]{20,}", r"sb_secret_[A-Za-z0-9_-]{20,}"])
    ctx.register_cli_command("ops-rules", "Shared SOUL rules: apply, check or show", _cli_setup, _cli)
    ctx.register_cli_command("ops", "Run an ops kit tool: " + ", ".join(sorted(TOOLS)), _ops_setup, _ops)
    ctx.register_hook("pre_gateway_dispatch", pre_gateway_dispatch)
    ctx.register_hook("on_kanban_dispatch_tick", on_kanban_dispatch_tick)     # acts only for the admin profile's dispatcher
    home = os.path.realpath(os.environ.get("HERMES_HOME") or _root())
    if "gateway" in " ".join(sys.argv) and home == os.path.realpath(_root()):   # once, from the root gateway only
        threading.Timer(30, _check_once).start()


def _selftest():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        root, plug, local = f"{d}/h", f"{d}/plug", f"{d}/local"
        for x in (f"{root}/profiles/team-qa", f"{root}/profiles/random", plug, local):
            os.makedirs(x)
        w = lambda p, t: open(p, "w", encoding="utf-8").write(t)
        w(f"{root}/SOUL.md", "You are the admin.\n")
        w(f"{root}/profiles/team-qa/SOUL.md", "You are QA.\n\n## Tail\n- keep\n")
        w(f"{root}/profiles/random/SOUL.md", "Random.\n\n\n")             # untouched, odd ending and all
        w(f"{plug}/10-all.md", "---\nprofiles: *\nexclude: random\n---\n- Rule A.\n")
        w(f"{plug}/20-team.md", "---\nprofiles: team-*\n---\n- Rule B (generic).\n")
        w(f"{local}/20-team.md", "---\nprofiles: team-*\n---\n- Rule B (local).\n")
        dirs = [plug, local]
        assert run("check", root=root, dirs=dirs) == ["default", "team-qa"]
        assert run("apply", root=root, dirs=dirs) == ["default", "team-qa"]
        qa = open(f"{root}/profiles/team-qa/SOUL.md", encoding="utf-8").read()
        assert qa.startswith("You are QA.\n\n## Tail\n- keep\n\n" + BEGIN) and "Rule B (local)" in qa and "generic" not in qa, qa
        assert "Rule B" not in open(f"{root}/SOUL.md", encoding="utf-8").read()
        assert open(f"{root}/profiles/random/SOUL.md", encoding="utf-8").read() == "Random.\n\n\n"
        assert run("check", root=root, dirs=dirs) == []                       # idempotent
        w(f"{plug}/10-all.md", "---\nprofiles: *\nexclude: random\n---\n- Rule A, edited.\n")
        assert run("apply", root=root, dirs=dirs) == ["default", "team-qa"]
        qa = open(f"{root}/profiles/team-qa/SOUL.md", encoding="utf-8").read()
        assert qa.count(BEGIN) == 1 and "Rule A, edited." in qa and "- Rule A.\n" not in qa
        os.remove(f"{plug}/10-all.md"); os.remove(f"{plug}/20-team.md"); os.remove(f"{local}/20-team.md")
        assert run("apply", root=root, dirs=dirs) == ["default", "team-qa"]   # no rules left: block removed
        assert open(f"{root}/SOUL.md", encoding="utf-8").read() == "You are the admin.\n"
        assert open(f"{root}/profiles/team-qa/SOUL.md", encoding="utf-8").read() == "You are QA.\n\n## Tail\n- keep\n"
        for x in ("team", "team-dev", "teamx", "solo"):
            os.makedirs(f"{root}/profiles/{x}")
        pms = leads(root)
        assert pms == {"team"}, pms
        pm, tm = {"profiles": "@pm"}, {"profiles": "@team", "exclude": "team-qa"}
        assert [n for n in ("team", "team-dev", "teamx", "solo") if applies(pm, n, pms)] == ["team"]
        assert [n for n in ("team", "team-dev", "team-qa", "teamx", "solo") if applies(tm, n, pms)] == ["team", "team-dev"]
        with open(f"{local}/coding-profiles", "w", encoding="utf-8") as fh:
            fh.write("solo\n")
        cd = {"profiles": "@coding", "exclude": "*-devops"}
        assert [n for n in ("team", "team-dev", "team-devops", "teamx", "solo") if applies(cd, n, pms, coders(dirs))] == ["team-dev", "solo"]
        assert coders([plug]) == set()
        w(f"{d}/jobs.json", json.dumps({"jobs": [{"id": "a1", "name": "issue handler"}, {"id": "b2", "name": "kanban doctor"}]}))
        assert doctor_job_id(f"{d}/jobs.json") == "b2" and doctor_job_id(f"{d}/missing.json") is None
        w(f"{root}/profiles/team-qa/auto-mode.json", json.dumps({"enabled": True, "since": "2026-11-03T22:28:12+05:30"}))
        assert auto_mode_line("team-qa", root) == "Auto mode: ON for this profile (since 2026-11-03T22:28)."
        assert auto_mode_line("default", root) == "Auto mode: OFF for this profile."     # no file = off
        assert auto_mode_line("random", root) == "" and _auto_mode_section({}) is not None
    out = "t_1 blocked kind=- @dev [blocked] x | y\nt_2 ready kind=- @qa [not-picked-up] z | \n"
    assert new_stuck(out, None) == (["t_1", "t_2"], False)          # first scan only learns the set
    assert new_stuck(out, ["t_1", "t_2"]) == (["t_1", "t_2"], False)
    assert new_stuck(out, ["t_1"]) == (["t_1", "t_2"], True)
    assert new_stuck("no stuck-looking cards", ["t_1"]) == ([], False)
    cases = {"<@222> can you check this": True, "  <@!222> hi": True, "<@&999> team, look": True, "@everyone heads up": True,
             "@here quick one": True, "<@111> what's pending?": False, "<@!111> hi": False, "<@&555> do this": False,
             "hey <@222> look": False, "what's pending?": False, "": False}
    for text, want in cases.items():                                   # the same cases as the old adapter patch
        assert leads_with_other_mention(text, "111", {"555"}) == want, text
    from types import SimpleNamespace as N
    me = N(id=111, roles=[N(id=555)])
    ev = lambda content, guild=N(me=me): N(raw_message=N(content=content, guild=guild))
    P, B, F = N(id=222, bot=False), N(id=111, bot=True), [N(filename="a.pdf")]
    m = lambda text, files=(), rt=None, ms=(): N(content=text, author=N(id=1), attachments=list(files), mentions=list(ms),
                                                reference=N(resolved=N(author=rt)) if rt is not None else None)
    for msg_, want in [(m("<@222>"), True), (m("Yes", rt=P), False), (m("", F, rt=P), True), (m("here <@222>", F), True),
                       (m("", F, ms=[P]), True), (m("", F), False), (m("use this", F), False), (m("", F, rt=B), False),
                       (m("<@111> and <@222>, see this", F), False)]:
        assert for_other_people(msg_, "111", {"555"}) == want, (msg_.content, want)   # files shared with a person
    assert pre_gateway_dispatch(event=ev("<@222> for you"))["action"] == "skip"
    assert pre_gateway_dispatch(event=ev("<@111> for the bot")) is None
    assert pre_gateway_dispatch(event=ev("<@222> in a DM", guild=None)) is None
    assert pre_gateway_dispatch(event=N(raw_message=None)) is None and pre_gateway_dispatch() is None
    routes = [{"platform": "discord", "chat_id": "10", "profile": "trading"},
              {"platform": "discord", "chat_id": "10", "thread_id": "11", "profile": "research"},
              {"platform": "discord", "chat_id": "20", "profile": "jobs"}]
    users = {"trading": {"1", "7"}, "research": {"1", "7"}, "jobs": {"1"}}.get
    g = lambda a, c, t="", dm=False: guest_block(a, c, t, dm, {"1"}, routes, lambda p: users(p) or set())
    assert g("1", "20") is None and g("1", "99") is None and g("1", "", dm=True) is None       # the admin: anywhere
    assert g("7", "10") is None and g("7", "10", "11") is None                                 # guest in their channel
    assert g("7", "20") and g("7", "99") and g("7", "", dm=True)                               # elsewhere and DMs: no
    assert guest_block("7", "99", "", True, set(), routes, users) is None                      # no admins set: off
    assert route_profile("10", "12", routes) == "trading" and route_profile("10", "11", routes) == "research"
    routes.append({"platform": "discord", "chat_id": "30", "profile": "studio"})        # collaborators by role
    allow = {"studio": {"1", "role:55"}, "jobs": {"1"}}.get
    gr = lambda a, c, roles: guest_block(a, c, "", False, {"1"}, routes, lambda p: allow(p) or set(), roles)
    assert gr("8", "30", {"55"}) is None and gr("8", "30", {"66"}) and gr("8", "20", {"55"})
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(f"{d}/profiles/studio")
        open(f"{d}/profiles/studio/.env", "w").write("DISCORD_ALLOWED_USERS=1\nDISCORD_ALLOWED_ROLES='55, 56'\n")
        assert profile_users("studio", d) == {"1", "role:55", "role:56"} and profile_users("none", d) == set()
    with tempfile.TemporaryDirectory() as d:                                                    # one shared source, exact copies
        src, dst = f"{d}/plugins/ops-core/rules", f"{d}/profiles/acme/plugins/ops-core/rules"
        os.makedirs(src), os.makedirs(dst)
        for path, text in ((f"{src}/1.md", "new"), (f"{dst}/1.md", "old"), (f"{dst}/gone.md", "x"), (f"{dst}/keep.txt", "x")):
            open(path, "w").write(text)
        assert sync_copies(d, src) == ["acme"] and sync_copies(d, src) == [] and sync_copies(d, dst) == []
        assert open(f"{dst}/1.md").read() == "new" and sorted(os.listdir(dst)) == ["1.md", "keep.txt"]
    print("selftest ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        _selftest()
    else:
        sys.exit("usage: python3 __init__.py --selftest   (the commands run as `hermes ops-rules ...`)")
