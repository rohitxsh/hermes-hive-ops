"""Shared quota logic for the quota governor, `quota-status`, `automode` and the quota-alert plugin.

Each profile's model chain is read from its own config.yaml on every call (model.provider, then
fallback_providers in order), so model and fallback changes are picked up without code changes.

Policy (owner's rules):
- The first two providers in a chain are fine to work on; scheduled work pauses only when it would
  land on the third (both first and second used up).
- A profile in auto mode may use the first provider fully, but pauses once the second provider's
  5-hour window reaches AUTO_CAP percent or any of its weekly windows reaches WEEKLY_CAP percent.
  Claude Code CLI shares the Claude limit, so in auto mode Claude Code runs are gated at the same caps.
- The same caps apply permanently to a profile whose home has quota-caps.json {"always_auto_caps": true} (a busy
  background agent), whether or not its auto mode is on (`caps()`). Its "cap_providers" list (e.g. ["claude"]) also caps
  those providers wherever they sit in the chain: if any explicitly named provider reaches a cap, scheduled work
  pauses even while another provider is answering (for example healthy Codex with capped Claude as its fallback).
- A machine can set its own caps in ~/agents/quota-caps.json, e.g. {"five_hour": 95, "weekly": 95, "all_modes": true,
  "wrap_margin": 3}: the percentages work stops at, the wrap-up margin, and with all_modes the caps apply to every
  profile whether auto mode is on or off. ~/agents/quota-no-caps (older switch) turns the caps off: work runs until used up.
  "track": ["claude"] limits usage handling to the listed providers: any other provider counts as available until it
  refuses (then FAIL_WINDOW / its own reset applies), so it runs until its real limit with no cap or wrap-up.
- Before a pause, work gets a wrap-up warning: once the profile is within WRAP_MARGIN points of the point
  where it would pause, `quota-status --gate` says "wrap up" so runs finish their step and save a handoff.
Nothing here is tied to particular providers: rules follow chain positions (first, second, third).
Usage is read for providers that report it (ChatGPT/Codex and Claude subscriptions today; add a reader in
`usage()` for others). Any provider, readable or not, counts as used up in a profile for FAIL_WINDOW after
Hermes gave up on it there (all retries failed, or the fallback couldn't start it, e.g. no login in that
profile), so API-key and credit providers are covered too. Usage that can't be read and shows no recent
failure counts as available.
"""
import datetime
import glob
import json
import os
import re
import subprocess
import time

HOME = os.path.expanduser("~")
HERMES_DIR = os.path.join(HOME, ".hermes")
HERMES = os.path.join(HOME, ".local", "bin", "hermes")
CACHE = os.path.join(HERMES_DIR, "quota-cache.json")
OWNER_PAUSE = os.path.join(HERMES_DIR, "owner-pause.json")  # background pauses set with the `pause` keyword
CACHE_TTL = 240          # seconds a usage reading is reused
AUTO_CAP = 70.0          # % of the second provider's 5-hour window that auto mode may use
WEEKLY_CAP = 80.0        # % of the second provider's weekly windows that auto mode may use
# A machine whose accounts are dedicated to its team can turn the auto-mode caps off with ~/agents/quota-no-caps.
NO_CAPS = os.path.exists(os.path.join(HOME, "agents", "quota-no-caps"))
WRAP_MARGIN = 10.0       # points before a pause point at which scheduled work is told to wrap up
FAIL_WINDOW = 3600       # seconds a provider Hermes gave up on in a profile counts as used up there
REJECT_WINDOW = 4 * 3600  # seconds a login that refuses the profile's configured model (e.g. a lapsed plan) counts as used up
EXHAUSTED = 99.5         # a window at or above this is used up
ALL_MODES = False        # machine caps apply with auto mode off too (quota-caps.json "all_modes")
TRACK = None             # providers whose usage is handled (quota-caps.json "track"); None = all readable ones


def team(profile):
    """The team a profile's owner pause covers: the default profile (the assistant) covers every profile, any other
    profile its name's first part, so acme-dev is in team acme with acme, acme-qa, ...; notes is a team of one."""
    p = profile or "default"
    return "*" if p == "default" else p.split("-")[0]


def owner_pauses():
    """Background pauses set with the `pause` keyword (owner-controls plugin): {team: {"since", "by"}}.
    A paused team's scheduled jobs and Kanban dispatch stay off and its plain gate says paused; chats keep working.
    An unreadable file pauses everything (fail safe)."""
    try:
        with open(OWNER_PAUSE) as fh:
            d = json.load(fh)
        teams = d.get("teams") if isinstance(d, dict) else None
        return teams if isinstance(teams, dict) else {"*": {"since": ""}}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return {"*": {"since": ""}}


def owner_pause(profile=None, pauses=None):
    """The pause covering this profile (the machine-wide one first), or None."""
    pauses = owner_pauses() if pauses is None else pauses
    return pauses.get("*") or pauses.get(team(profile))


def set_owner_pause(team_key, on, by=""):
    """Turn a team's pause on or off ("*" off clears every pause). Returns the pauses now in force."""
    pauses = owner_pauses()
    if on:
        pauses[team_key] = {"since": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "by": by}
    elif team_key == "*":
        pauses = {}
    else:
        pauses.pop(team_key, None)
    tmp = OWNER_PAUSE + ".tmp"
    with open(tmp, "w") as fh:
        json.dump({"teams": pauses}, fh)
    os.replace(tmp, OWNER_PAUSE)
    return pauses

def background_context(env=None):
    """True inside a Kanban worker or a scheduled job (Hermes sets these for them, not for chats)."""
    env = os.environ if env is None else env
    return bool(env.get("HERMES_KANBAN_TASK") or env.get("HERMES_CRON_SESSION"))


def machine_caps(cfg):
    """Apply a machine's ~/agents/quota-caps.json (see the module doc); quota-no-caps lifts the caps to 'used up'."""
    global AUTO_CAP, WEEKLY_CAP, WRAP_MARGIN, ALL_MODES, TRACK
    TRACK = tuple(cfg["track"]) if cfg.get("track") else None
    AUTO_CAP = float(cfg.get("five_hour", AUTO_CAP))
    WEEKLY_CAP = float(cfg.get("weekly", WEEKLY_CAP))
    WRAP_MARGIN = float(cfg.get("wrap_margin", WRAP_MARGIN))
    ALL_MODES = bool(cfg.get("all_modes", ALL_MODES))
    if NO_CAPS:
        AUTO_CAP = WEEKLY_CAP = EXHAUSTED


try:
    with open(os.path.join(HOME, "agents", "quota-caps.json")) as _fh:
        machine_caps(json.load(_fh) or {})
except (OSError, ValueError):
    machine_caps({})

AUTO_FILE = "auto-mode.json"
AUTO_JOB = "Auto mode"
CLAUDE_PLUGIN = os.path.join(HERMES_DIR, "plugins", "claude-subscription-directsdk-experimental")
NAMES = {"openai-codex": "ChatGPT (Codex)", "nous": "Nous", "openrouter": "OpenRouter"}


def provider_name(provider):
    if provider and provider.startswith("claude"):
        return "Claude"
    return NAMES.get(provider, provider or "?")


def is_claude(provider):
    return bool(provider) and provider.startswith("claude")


# ---------- profiles, chains, auto mode ----------

def profiles():
    yield "default", HERMES_DIR
    for home in sorted(glob.glob(os.path.join(HERMES_DIR, "profiles", "*"))):
        if os.path.isfile(os.path.join(home, "config.yaml")):
            yield os.path.basename(home), home


def profile_home(name):
    return HERMES_DIR if name in ("default", "", None) else os.path.join(HERMES_DIR, "profiles", name)


def current_profile():
    home = os.path.realpath(os.environ.get("HERMES_HOME") or HERMES_DIR)
    return "default" if home == os.path.realpath(HERMES_DIR) else os.path.basename(home)


def load_config(home):
    import yaml
    with open(os.path.join(home, "config.yaml")) as fh:
        return yaml.safe_load(fh) or {}


def chain(home=None, cfg=None):
    cfg = cfg if cfg is not None else load_config(home)
    out = []
    for p in [(cfg.get("model") or {}).get("provider")] + [f.get("provider") for f in cfg.get("fallback_providers") or []]:
        if p and p not in out:
            out.append(p)
    return out


GOV_STATE = os.path.join(HERMES_DIR, "quota-guard.json")


def load_gov_state():
    """The governor's record of what it paused (shared with `automode`)."""
    try:
        with open(GOV_STATE) as fh:
            s = json.load(fh)
    except (OSError, ValueError):
        s = {}
    paused = s.get("paused", {})
    if isinstance(paused, list):  # first version kept a list of {profile, id, name}
        paused = {f"{j['profile']}:{j['id']}": j for j in paused}
    return {"paused": paused, "kanban_blocked": s.get("kanban_blocked", []), "kanban_allowed": s.get("kanban_allowed"),
            "wrapping": s.get("wrapping", []),
            "owner_paused": s.get("owner_paused") if isinstance(s.get("owner_paused"), list) else []}


def save_gov_state(state):
    tmp = GOV_STATE + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(state, fh)
    os.replace(tmp, GOV_STATE)


DRAIN = os.path.join(HERMES_DIR, "restart-idle-drain.json")  # hermes-restart-idle's marker (same path and format there)


def restart_drain(now=None):
    """(marker, live) for hermes-restart-idle's Kanban drain, or (None, False). While a restart waits it sets
    kanban.dispatch_profiles to [] and keeps the previous allowlist in the marker's "saved", which it writes back
    afterwards; live = the run that wrote it is still going and before its deadline."""
    try:
        with open(DRAIN) as fh:
            m = json.load(fh)
        if not isinstance(m.get("saved"), list):
            return None, False
    except (OSError, ValueError, AttributeError):
        return None, False
    try:
        with open(f"/proc/{int(m['pid'])}/cmdline", "rb") as fh:
            live = b"restart-idle" in fh.read() and (now or time.time()) < float(m.get("until", 0))
    except (OSError, ValueError, TypeError, KeyError):
        live = False
    return m, live


def save_drain(m):
    tmp = DRAIN + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(m, fh)
    os.replace(tmp, DRAIN)


def auto_mode(home):
    try:
        with open(os.path.join(home, AUTO_FILE)) as fh:
            return bool(json.load(fh).get("enabled"))
    except (OSError, ValueError):
        return False


CAPS_FILE = "quota-caps.json"


def caps_always(home):
    """True when the owner made the auto-mode caps permanent for this profile (<home>/quota-caps.json)."""
    try:
        with open(os.path.join(home, CAPS_FILE)) as fh:
            return bool(json.load(fh).get("always_auto_caps"))
    except (OSError, ValueError):
        return False


def caps(home):
    """Whether the auto-mode caps apply to this profile: auto mode is on, or the caps are always on."""
    return ALL_MODES or auto_mode(home) or caps_always(home)


PAID_API = ("openai-api", "anthropic", "deepseek")   # pay-per-use API keys, no subscription windows
# A paid provider that needs a sealed key counts only once that key exists, so turning paid fallback on before the
# key is sealed doesn't resume work straight into "no credentials" failures.
PAID_KEYS = {"deepseek": ("deepseek_api_key", "DEEPSEEK_API_KEY")}
_SEALED = {}


def paid_usable(provider):
    name, env = PAID_KEYS.get(provider, (None, None))
    if not name or os.environ.get(env):
        return True
    if name not in _SEALED:
        try:
            _SEALED[name] = subprocess.run(["sudo", "-n", "test", "-e", f"/etc/credstore.encrypted/{name}"],
                                           capture_output=True, timeout=10).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            _SEALED[name] = False
    return _SEALED[name]


def paid_ok(home):
    """True when the owner lets scheduled work continue on paid API fallbacks once the subscriptions are used up
    ("paid_api_fallback": true in <home>/quota-caps.json; set hard spend limits on those keys)."""
    try:
        with open(os.path.join(home, CAPS_FILE)) as fh:
            return bool(json.load(fh).get("paid_api_fallback"))
    except (OSError, ValueError):
        return False


def _paid_ahead(providers, i, paid):
    return paid and any(p in PAID_API and paid_usable(p) for p in providers[i:])


def cap_providers(home):
    """Providers the owner capped wherever they sit in this profile's chain ("cap_providers" in quota-caps.json)."""
    try:
        with open(os.path.join(home, CAPS_FILE)) as fh:
            return tuple(str(p) for p in json.load(fh).get("cap_providers") or ())
    except (OSError, ValueError):
        return ()


def _named(provider, names):
    return any(provider == n or (n == "claude" and is_claude(provider)) for n in names)


def tracked(provider):
    """Whether this machine handles the provider's usage at all (quota-caps.json "track")."""
    return TRACK is None or _named(provider, TRACK)


# ---------- usage readers ----------

def _window(label, used, resets_at):
    return {"label": label, "used": float(used), "resets_at": resets_at}


def pool_windows(auth, now):
    """Codex credential pool record: one 100% window while every login is out of quota."""
    entries = (auth.get("credential_pool") or {}).get("openai-codex") or []
    resets = [e.get("last_error_reset_at") or 0 for e in entries
              if e.get("last_status") == "exhausted" and (e.get("last_error_reset_at") or 0) > now]
    if entries and len(resets) == len(entries):
        iso = datetime.datetime.fromtimestamp(min(resets), datetime.timezone.utc).isoformat()
        return [_window("limit", 100.0, iso)]
    return [_window("limit", 0.0, None)] if entries else None


def codex_from_snapshot_windows(windows):
    """Hermes usage windows ('Session', 'Weekly') -> our shape ('5-hour', 'weekly')."""
    label = {"session": "5-hour", "weekly": "weekly"}
    return [_window(label.get(str(w.get("label", "")).lower(), str(w.get("label", ""))), w["used_percent"], w.get("resets_at"))
            for w in windows if w.get("used_percent") is not None]


def _read_codex():
    try:
        out = subprocess.run([HERMES, "usage", "--provider", "openai-codex", "--json"],
                             capture_output=True, text=True, timeout=90).stdout
        windows = codex_from_snapshot_windows(json.loads(out[out.index("{"):]).get("windows") or [])
        if windows:
            return windows
    except (ValueError, OSError, subprocess.SubprocessError):
        pass
    try:  # a pool-only login can't be read while rate-limited; the pool records the limit itself
        with open(os.path.join(HERMES_DIR, "auth.json")) as fh:
            return pool_windows(json.load(fh), time.time())
    except (OSError, ValueError):
        return None


_CLAUDE_SNIPPET = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
import directsdk_setup as d
# Claude Code reports plan usage only with nonessential traffic on; keep telemetry and error reports off.
d.QUIET_TRAFFIC = {"DISABLE_TELEMETRY": "1", "DISABLE_ERROR_REPORTING": "1"}
env = dict(os.environ, CLAUDE_CONFIG_DIR=os.path.expanduser("~/.claude"))
limits, reason = d.fetch_usage(env=env, timeout=30)
print(json.dumps({"limits": limits, "reason": reason}))
"""


def claude_windows_from_limits(limits):
    names = (("five_hour", "5-hour"), ("seven_day", "weekly"), ("seven_day_opus", "Opus weekly"),
             ("seven_day_sonnet", "Sonnet weekly"))
    out = []
    for key, label in names:
        w = limits.get(key)
        if isinstance(w, dict) and isinstance(w.get("utilization"), (int, float)):
            u = float(w["utilization"])
            out.append(_window(label, u * 100.0 if u <= 1 and isinstance(w["utilization"], float) else u, w.get("resets_at")))
    # Per-model limits (Fable has its own weekly one): tagged with the model so profile_usage applies them only to
    # profiles whose Claude models all fall under it.
    for w in limits.get("model_scoped") or []:
        if isinstance(w, dict) and w.get("display_name") and isinstance(w.get("utilization"), (int, float)):
            u = float(w["utilization"])
            win = _window(f"{w['display_name']} weekly", u * 100.0 if u <= 1 and isinstance(w["utilization"], float) else u,
                          w.get("resets_at"))
            win["model"] = str(w["display_name"]).lower()
            out.append(win)
    return out


def _read_claude():
    if not os.path.isdir(CLAUDE_PLUGIN):
        return None
    env = dict(os.environ, PATH=os.path.join(HOME, ".local", "bin") + ":" + os.environ.get("PATH", "/usr/bin:/bin"))
    env.pop("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", None)
    try:
        r = subprocess.run(["/usr/bin/python3", "-c", _CLAUDE_SNIPPET, CLAUDE_PLUGIN],
                           capture_output=True, text=True, timeout=90, env=env)
        data = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError, OSError, subprocess.SubprocessError):
        return None
    return claude_windows_from_limits(data["limits"]) if isinstance(data.get("limits"), dict) else None


def _load_cache():
    try:
        with open(CACHE) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _save_cache(cache):
    tmp = CACHE + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(cache, fh)
    os.replace(tmp, CACHE)


def usage(provider, fresh=False, allow_fetch=True):
    """Windows [{label, used, resets_at}] for a provider, or None when unknown. Cached CACHE_TTL s."""
    key = "claude" if is_claude(provider) else provider
    cache = _load_cache()
    hit = cache.get(key)
    if hit and not fresh and time.time() - hit.get("at", 0) < CACHE_TTL:
        return hit.get("windows")
    if not allow_fetch:
        return hit.get("windows") if hit and time.time() - hit.get("at", 0) < 3 * CACHE_TTL else None
    reader = _read_codex if key == "openai-codex" else _read_claude if key == "claude" else None
    if reader is None:
        return None
    windows = reader()
    cache = _load_cache()
    cache[key] = {"at": time.time(), "windows": windows}
    try:
        _save_cache(cache)
    except OSError:
        pass
    return windows


# ---------- decisions ----------

def used_up(windows):
    return [w for w in windows or [] if w["used"] >= EXHAUSTED]


def pauser():
    return "work pauses" if ALL_MODES else "auto mode pauses"


def own(windows):
    """The provider's own windows: a model-specific limit (e.g. Fable weekly) only counts once it is used up."""
    return [w for w in windows or [] if not w.get("model")]


def five_hour(windows):
    return next((w for w in windows or [] if w["label"] == "5-hour"), None)


def auto_cap(provider, windows):
    """Why auto mode must stop on this (second) provider, or "" while it is under both caps."""
    if NO_CAPS:
        return ""
    w = five_hour(windows)
    if w and w["used"] >= AUTO_CAP:
        return (f"{provider_name(provider)}'s 5-hour window is at {w['used']:.0f}% (auto-mode cap {AUTO_CAP:.0f}%), "
                f"resets {local_time(w['resets_at'])}")
    for w in own(windows):
        if w["label"].endswith("weekly") and w["used"] >= WEEKLY_CAP:
            return (f"{provider_name(provider)}'s {w['label']} limit is at {w['used']:.0f}% (auto-mode cap {WEEKLY_CAP:.0f}%), "
                    f"resets {local_time(w['resets_at'])}")
    return ""


def active_index(providers, getu):
    """Index of the first provider in the chain that isn't used up (unknown counts as available)."""
    for i, p in enumerate(providers):
        if paid_usable(p) and not used_up(getu(p)):
            return i
    return len(providers)


def local_time(iso):
    try:
        return datetime.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone().strftime("%a %H:%M")
    except (TypeError, ValueError):
        return "unknown"


def describe(windows):
    if windows is None:
        return "usage unknown"
    if windows and windows[0]["label"] == "failing":
        return f"failing in this profile (Hermes gave up on it; retried after {local_time(windows[0]['resets_at'])})"
    return ", ".join(f"{w['label']} {w['used']:.0f}% used" + (f" (resets {local_time(w['resets_at'])})" if w.get("resets_at") else "")
                     for w in windows) or "no limits reported"


def run_allowed(providers, auto, getu, capped=(), paid=False):
    """(allowed, reason) for scheduled work of a profile. ``capped``: providers capped wherever they are (auto caps on).
    ``paid`` (paid_ok): a paid API provider still ahead in the chain keeps work running past every cap."""
    # a paid backup without balance is no backup: the subscription behind it still counts as the second provider
    providers = [p for p in providers if not (p in PAID_API and used_up(getu(p)))] or providers
    if not providers:
        return True, ""
    i = active_index(providers, getu)
    if _paid_ahead(providers, i, paid):
        return True, ""
    if auto:
        for provider in providers:
            if _named(provider, capped):
                why = auto_cap(provider, getu(provider))
                if why:
                    return False, f"{why} (capped for this profile)"
    if i >= min(2, len(providers)):
        return False, (f"{provider_name(providers[0])} and {provider_name(providers[1])} are both used up "
                       f"({describe(getu(providers[0]))}; {describe(getu(providers[1]))})" if len(providers) > 1
                       else f"{provider_name(providers[0])} is used up ({describe(getu(providers[0]))})")
    if auto and i == 1:
        why = auto_cap(providers[1], getu(providers[1]))
        if why:
            return False, f"{provider_name(providers[0])} is used up and {why}"
    return True, ""


def claude_code_allowed(auto, getu):
    """Claude Code CLI shares the Claude limit: capped at AUTO_CAP / WEEKLY_CAP in auto mode, else until used up."""
    windows = getu("claude")
    if used_up(windows):
        return False, f"Claude is used up ({describe(windows)})"
    why = auto_cap("claude", windows) if auto else ""
    near = [w for w in own(windows) if w["used"] >= EXHAUSTED - WRAP_MARGIN]
    if not why and near:  # a run started this close to the limit would likely be cut off mid-way
        why = (f"Claude's {near[0]['label']} limit is at {near[0]['used']:.0f}%, too close to the limit to start a run, "
               f"resets {local_time(near[0]['resets_at'])}")
    return (False, why) if why else (True, "")


# A worker stopped by a usage limit logs a RateLimitError, then the provider's own reset as a cooldown (same session tag):
# that provider counts as used up in the profile until the reset, so the dispatcher stops restarting it every few minutes.
_RATE = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+ WARNING \[([^\]]+)\] agent\.conversation_loop: API call failed "
                   r"\(attempt \d+/\d+\) error_type=RateLimitError .*?provider=(\S+)")
_RESET = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ INFO \[([^\]]+)\] root: Rate-limit backoff .*?cooldown (\d+) s "
                    r"\([^)]*provider reset\)")
# A scheduled job that finds Codex exhausted never makes the call; it logs only this (the assistant's quota-status
# said "answering now" for an hour while every other profile said used up).
_JOB_RESET = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ WARNING cron\.scheduler: .*Codex provider quota exhausted \(429\); retry after (\d+)s")
# A model call that answered: clears an earlier rate-limit cooldown for that provider (a 429's cooldown kept Codex
# marked used up for days although it answered again the same afternoon, so every agent ran on Claude).
_OK = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ INFO .*agent\.conversation_loop: API call #\d+: model=\S+ provider=(\S+) ")
_FAIL = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ .*?(?:Fallback to (\S+) failed|API call failed after \d+ retries\..*\| provider=(\S+))")


_REJECT = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ .*Model entitlement rejection: this account is not entitled to (\S+) via (\S+?);")
# The whole account refuses every request (subscription billing, an unfunded API key): no model change helps.
_BLOCKED = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ .*\bprovider=(\S+) .*(?:OAuth authentication is currently not "
                      r"allowed|payment is past due|credit balance is too low|requires available credits|"
                      r"Usage credits are required|HTTP 402\b)")
PROBE_EVERY = 1800       # seconds between live probes of a provider that refused for billing
BILLING_PROBES = os.path.join(HERMES_DIR, "quota-billing.json")  # {provider: {"at": time, "ok": answered}}


def _billing_probes():
    try:
        with open(BILLING_PROBES) as fh:
            return json.load(fh) or {}
    except (OSError, ValueError):
        return {}


def probe(provider, home):
    """True when `provider` answers one minimal request in this profile, False when it refuses, None when unknown.
    shortcut: probes fallback entries only (`hermes fallback check --live`); a refused primary keeps the 4 h time rule
    unless another profile has it as a fallback; add a primary probe if a billing-refused primary keeps failing runs."""
    name = "default" if os.path.realpath(home) == os.path.realpath(HERMES_DIR) else os.path.basename(home)
    try:
        r = subprocess.run([HERMES, "--profile", name, "fallback", "check", "--live", "--json"],
                           capture_output=True, text=True, timeout=180)
        res = [x for x in json.loads(r.stdout[r.stdout.index("{"):])["results"] if x.get("provider") == provider]
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return None
    return None if not res or res[0].get("inference_ready") is None else bool(res[0]["inference_ready"])


def _log_tail(path, budget=12_000_000):
    """Lines of the last `budget` bytes of agent.log and its rotated copies, oldest first. A busy profile writes over a
    MB an hour and rotates at 5 MB, so agent.log alone often holds less than REJECT_WINDOW (4 h)."""
    chunks = []
    for p in [path] + [f"{path}.{i}" for i in range(1, 4)]:
        try:
            with open(p, "rb") as fh:
                size = os.fstat(fh.fileno()).st_size
                fh.seek(max(0, size - budget))
                chunks.append(fh.read())
        except OSError:
            continue
        budget -= size
        if budget <= 0:
            break
    return b"".join(reversed(chunks)).decode("utf-8", "replace").splitlines()


def recent_failures(home, now=None, prober=None):
    """{provider: time} of providers Hermes gave up on in this profile within FAIL_WINDOW (from its agent.log).
    A provider that refused the profile's configured model counts for REJECT_WINDOW instead, as if it failed just now:
    its usage reads 0%, so nothing else would show that it can't answer. Changing the model clears it.
    A billing refusal (_BLOCKED) counts until a live probe made after it answers; while probes are still refused it
    counts with no end, and with no probe result it falls back to REJECT_WINDOW. ``prober(provider, home)`` (the
    governor passes `probe`) is called at most every PROBE_EVERY per provider; others only read recorded results."""
    now = now or time.time()
    lines = _log_tail(os.path.join(home, "logs", "agent.log"))
    out, models, billing, limited, resets = {}, None, {}, {}, {}
    for line in lines:
        if "provider=" not in line and "Fallback to " not in line and "entitlement rejection" not in line \
                and "Rate-limit backoff" not in line and "quota exhausted (429)" not in line:
            continue
        m = _OK.match(line)
        if m:
            resets.pop(m.group(2), None)   # it answered: a cooldown logged before this is over, a later one counts again
            continue
        m = _RATE.match(line)
        if m:
            limited[m.group(1)] = m.group(2)
            continue
        m = _RESET.match(line) or _JOB_RESET.match(line)
        if m:
            p = limited.get(m.group(2)) if m.re is _RESET else "openai-codex"
            t = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
            end = t + min(int(m.group(m.re.groups)), 7 * 86400)
            if p and now < end and end > resets.get(p, (0, 0))[1]:
                resets[p] = (t, end)
            continue
        m = _BLOCKED.match(line)
        if m:  # an account-level refusal (billing), whatever model is configured: decided after the scan
            t = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
            billing[m.group(2)] = max(billing.get(m.group(2), 0.0), t)
            continue
        m = _REJECT.match(line)
        if m:
            t = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
            if models is None:
                try:
                    cfg = load_config(home)
                except (OSError, ImportError):
                    cfg = {}
                models = {(e.get("provider"), e.get("default") or e.get("model"))
                          for e in [cfg.get("model") or {}] + list(cfg.get("fallback_providers") or []) if isinstance(e, dict)}
            if now - t < REJECT_WINDOW and (m.group(3), m.group(2)) in models:
                out[m.group(3)] = now if now - t >= FAIL_WINDOW else max(out.get(m.group(3), 0.0), t)
            continue
        m = _FAIL.match(line)
        if m:
            t = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
            if now - t < FAIL_WINDOW:
                p = m.group(2) or m.group(3)
                out[p] = max(out.get(p, 0.0), t)
    for p, (t, end) in resets.items():
        out[p] = max(out.get(p, 0.0), end - FAIL_WINDOW)   # profile_usage adds FAIL_WINDOW back: used up until the reset
    probes = _billing_probes()
    dry = [p for p, r in probes.items() if p in PAID_API and p not in billing and not r.get("ok")]
    if dry:  # a paid key empty at its last probe still is, also once its refusal has scrolled out of the log tail
        try:
            mine = chain(home)
        except (OSError, ImportError):
            mine = []
        billing.update({p: 0.0 for p in dry if p in mine})
    for p, t in billing.items():
        last = probes.get(p)
        if prober and time.time() - t >= PROBE_EVERY and (not last or time.time() - last["at"] >= PROBE_EVERY):
            ok = prober(p, home)
            if ok is not None:
                last = probes[p] = {"at": time.time(), "ok": ok}
                tmp = BILLING_PROBES + ".tmp"
                with open(tmp, "w") as fh:
                    json.dump(probes, fh)
                os.replace(tmp, BILLING_PROBES)
        if last and last["at"] > t:
            if not last["ok"]:
                out[p] = now  # still refused at the last probe: paused until a probe answers
        elif now - t < REJECT_WINDOW:
            out[p] = now if now - t >= FAIL_WINDOW else max(out.get(p, 0.0), t)
    return out


def claude_models(home):
    """Lower-case Claude model names this profile can run on (primary and fallbacks); [] when unknown."""
    try:
        cfg = load_config(home)
    except (OSError, ImportError):
        return []
    entries = [cfg.get("model") or {}] + list(cfg.get("fallback_providers") or [])
    return [str(e.get("default") or e.get("model") or "").lower() for e in entries
            if isinstance(e, dict) and is_claude(e.get("provider"))]


def scope_claude(windows, models):
    """Drop per-model windows that don't cover every Claude model of the profile (unknown models: drop them all)."""
    # The provider names Mythos's quota bucket Fable (also used in its 429 responses).
    def covered(bucket, model):
        return bucket in model or (bucket == "fable" and model.startswith("claude-mythos-"))
    return [w for w in windows if not w.get("model") or
            (models and all(covered(w["model"], m) for m in models))]


def profile_usage(home, getu, now=None, models=None, prober=None):
    """getu for one profile: a provider that failed there recently counts as used up until FAIL_WINDOW passes."""
    failed = recent_failures(home, now, prober)
    models = claude_models(home) if models is None else models

    def get(provider):
        if provider in failed:
            until = datetime.datetime.fromtimestamp(failed[provider] + FAIL_WINDOW, datetime.timezone.utc).isoformat()
            return [_window("failing", 100.0, until)]
        if not tracked(provider):  # untracked: available until it refuses
            return None
        ws = getu(provider)
        return scope_claude(ws, models) if ws and is_claude(provider) else ws
    return get


def wrap_up(providers, auto, getu, capped=(), paid=False):
    """Why scheduled work should finish its current step and stop soon ("" if not): the profile is within
    WRAP_MARGIN points of the point where the governor pauses it."""
    if not providers or not run_allowed(providers, auto, getu, capped)[0] or _paid_ahead(providers, active_index(providers, getu), paid):
        return ""
    i, last = active_index(providers, getu), min(1, len(providers) - 1)
    if auto and not NO_CAPS:
        for provider in providers:
            if not _named(provider, capped):
                continue
            ws = getu(provider) or []
            w = five_hour(ws)
            if w and w["used"] >= AUTO_CAP - WRAP_MARGIN:
                return f"{provider_name(provider)}'s 5-hour window is at {w['used']:.0f}% (this profile pauses at {AUTO_CAP:.0f}%)"
            w = next((w for w in own(ws) if w["label"].endswith("weekly") and w["used"] >= WEEKLY_CAP - WRAP_MARGIN), None)
            if w:
                return f"{provider_name(provider)}'s {w['label']} limit is at {w['used']:.0f}% (this profile pauses at {WEEKLY_CAP:.0f}%)"

    def close(k):
        ws = getu(providers[k]) or []
        name = provider_name(providers[k])
        if auto and k == 1:
            w = five_hour(ws)
            if w and w["used"] >= AUTO_CAP - WRAP_MARGIN:
                return f"{name}'s 5-hour window is at {w['used']:.0f}% ({pauser()} at {AUTO_CAP:.0f}%)"
            w = next((w for w in own(ws) if w["label"].endswith("weekly") and w["used"] >= WEEKLY_CAP - WRAP_MARGIN), None)
            return f"{name}'s {w['label']} limit is at {w['used']:.0f}% ({pauser()} at {WEEKLY_CAP:.0f}%)" if w else ""
        w = next((w for w in own(ws) if w["used"] >= EXHAUSTED - WRAP_MARGIN), None)
        return f"{name}'s {w['label']} limit is at {w['used']:.0f}%" if w else ""

    if i == last:
        return close(i)
    if i == 0 and last == 1:  # on the first provider: only matters when the second can't take over
        second = getu(providers[1])
        if used_up(second) or (auto and auto_cap(providers[1], second)):
            why = close(0)
            return f"{why}, and {provider_name(providers[1])} can't take over" if why else ""
    return ""


def selftest_model_scoped():
    lim = {"five_hour": {"utilization": 2, "resets_at": "x"},
           "model_scoped": [{"display_name": "Fable", "utilization": 100, "resets_at": "y"}]}
    ws = claude_windows_from_limits(lim)
    assert [w["label"] for w in ws] == ["5-hour", "Fable weekly"] and ws[1]["model"] == "fable" and ws[1]["used"] == 100.0
    assert len(scope_claude(ws, ["claude-fable-5-1[1m]"])) == 2                        # Fable-only profile: applies
    assert len(scope_claude(ws, ["claude-fable-5-1[1m]", "claude-opus-5-5[1m]"])) == 1  # Opus fallback: doesn't
    assert len(scope_claude(ws, ["claude-opus-5-5[1m]"])) == 1 and len(scope_claude(ws, [])) == 1
    assert used_up(scope_claude(ws, ["claude-fable-5-1[1m]"])) and not used_up(scope_claude(ws, ["claude-opus-5-5"]))
    assert used_up(scope_claude(ws, ["claude-mythos-5-2"]))  # provider calls this quota bucket Fable
    assert len(scope_claude(ws, ["claude-mythos-5-2", "claude-opus-5-5"])) == 1


def selftest():
    assert team(None) == team("default") == "*" and team("acme") == team("acme-dev") == "acme" and team("notes") == "notes"
    assert owner_pause("acme-qa", {"acme": {"since": "x"}}) and not owner_pause("notes", {"acme": {"since": "x"}})
    assert owner_pause("notes", {"*": {"since": "x"}}) and not owner_pause("default", {"acme": {"since": "x"}})
    global NO_CAPS, AUTO_CAP, WEEKLY_CAP, WRAP_MARGIN, ALL_MODES, BILLING_PROBES
    NO_CAPS, AUTO_CAP, WEEKLY_CAP, WRAP_MARGIN, ALL_MODES = False, 70.0, 80.0, 10.0, False  # check the default cap logic
    selftest_model_scoped()
    full = lambda p: [_window("5-hour", 100.0, "z")]
    ok, why = run_allowed(["openai-codex"], False, full)                  # a one-provider chain that is used up
    assert not ok and "is used up" in why, why
    def fake(table):
        return lambda p: table.get("claude" if is_claude(p) else p)
    c = ["openai-codex", "claude-subscription-directsdk-experimental", "nous", "openrouter"]
    ok = [_window("5-hour", 10, None), _window("weekly", 20, None)]
    out5 = [_window("5-hour", 100, "2026-10-25T01:00:00+00:00"), _window("weekly", 50, None)]
    outw = [_window("5-hour", 3, None), _window("weekly", 100, "2026-10-30T18:00:00+00:00")]
    c71 = [_window("5-hour", 71, "2026-10-25T03:00:00+00:00"), _window("weekly", 20, None)]
    assert run_allowed(c, False, fake({"openai-codex": ok, "claude": ok})) == (True, "")
    assert run_allowed(c, False, fake({"openai-codex": out5, "claude": c71}))[0]      # second provider is fine to use
    paidc = ["openai-codex", "claude-subscription-directsdk-experimental", "openai-api", "anthropic"]
    assert not run_allowed(paidc, False, fake({"openai-codex": out5, "claude": outw}))[0]          # no opt-in: pause
    assert run_allowed(paidc, False, fake({"openai-codex": out5, "claude": outw}), paid=True)[0]   # opt-in: API credits
    assert run_allowed(paidc, True, fake({"openai-codex": out5, "claude": c71}), ("claude",), paid=True)[0]
    assert wrap_up(paidc, False, fake({"openai-codex": out5, "claude": outw}), paid=True) == ""
    assert not run_allowed(c, True, fake({"openai-codex": out5, "claude": c71}))[0]   # auto mode stops at 70%
    assert run_allowed(c, True, fake({"openai-codex": ok, "claude": c71}))[0]         # primary still fine
    assert not run_allowed(c, False, fake({"openai-codex": outw, "claude": out5}))[0] # weekly-out + Claude out: third tier
    assert run_allowed(c, True, fake({"openai-codex": outw, "claude": ok}))[0]        # weekly limit counts as used up
    assert run_allowed(c, True, fake({"openai-codex": out5}))[0]                      # Claude unknown -> allowed
    w81 = [_window("5-hour", 10, None), _window("weekly", 81, "2026-10-30T18:00:00+00:00")]
    opus81 = [_window("5-hour", 10, None), _window("weekly", 40, None), _window("Opus weekly", 81, None)]
    assert not run_allowed(c, True, fake({"openai-codex": out5, "claude": w81}))[0]   # auto mode stops at 80% weekly
    assert not run_allowed(c, True, fake({"openai-codex": out5, "claude": opus81}))[0]
    assert run_allowed(c, False, fake({"openai-codex": out5, "claude": w81}))[0]      # outside auto mode: no weekly cap
    assert run_allowed(c, True, fake({"openai-codex": ok, "claude": w81}))[0]         # caps only bite on the second provider
    assert not claude_code_allowed(True, fake({"claude": w81}))[0]
    assert claude_code_allowed(False, fake({"claude": w81}))[0]
    assert not claude_code_allowed(True, fake({"claude": c71}))[0]
    c92 = [_window("5-hour", 92, None), _window("weekly", 30, None)]
    c62 = [_window("5-hour", 62, None), _window("weekly", 30, None)]
    assert not claude_code_allowed(False, fake({"claude": c92}))[0]                 # too close to start a Claude Code run
    assert wrap_up(c, False, fake({"openai-codex": out5, "claude": c92}))           # last allowed provider nearly out
    assert not wrap_up(c, False, fake({"openai-codex": out5, "claude": c62}))
    assert wrap_up(c, True, fake({"openai-codex": out5, "claude": c62}))            # auto: near the 70% cap
    assert wrap_up(c, True, fake({"openai-codex": [_window("5-hour", 95, None)], "claude": c71}))  # primary nearly out, Claude capped
    assert not wrap_up(c, True, fake({"openai-codex": ok, "claude": c71}))
    assert not wrap_up(c, True, fake({"openai-codex": out5, "claude": c71}))        # already paused: no wrap-up
    import tempfile
    home = tempfile.mkdtemp()
    __import__('atexit').register(__import__('shutil').rmtree, home, True)  # selftest leaves nothing in /tmp
    os.makedirs(os.path.join(home, "logs"))
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(os.path.join(home, "logs", "agent.log"), "w") as fh:
        fh.write(f"{stamp},1 WARNING [x] agent.chat_completion_helpers: Fallback to openai-codex failed: provider not configured\n"
                 f"{stamp},2 ERROR [x] agent.conversation_loop: API call failed after 3 retries. HTTP 429: limit | provider=claude-x model=m\n"
                 "2020-01-01 00:00:00,0 ERROR agent.conversation_loop: API call failed after 3 retries. HTTP 402 | provider=nous model=m\n")
    assert set(recent_failures(home)) == {"openai-codex", "claude-x"}
    lim = os.path.join(home, "lim"); os.makedirs(os.path.join(lim, "logs"))
    with open(os.path.join(lim, "logs", "agent.log"), "w") as fh:
        fh.write(f"{stamp},1 WARNING [s1] agent.conversation_loop: API call failed (attempt 1/3) error_type=RateLimitError "
                 "thread=T provider=codex-q base_url=u model=m\n"
                 f"{stamp},2 INFO [s1] root: Rate-limit backoff level 0: cooldown 10800 s (180.0 min, backoff#1, provider reset)\n"
                 f"{stamp},3 INFO [s2] root: Rate-limit backoff level 0: cooldown 10800 s (180.0 min, backoff#1, provider reset)\n")
    assert set(recent_failures(lim, time.time() + 2 * 3600)) == {"codex-q"}            # past FAIL_WINDOW, before the reset
    assert not recent_failures(lim, time.time() + 4 * 3600)                              # reset passed
    later = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() + 60))
    with open(os.path.join(lim, "logs", "agent.log"), "a") as fh:   # the provider answered again after the cooldown began
        fh.write(f"{later},4 INFO [s3] agent.conversation_loop: API call #1: model=m provider=codex-q in=1 out=1 total=2 latency=1s id=r\n")
    assert not recent_failures(lim, time.time() + 2 * 3600)
    with open(os.path.join(lim, "logs", "agent.log"), "a") as fh:   # limited again, for less time than the first cooldown
        fh.write(f"{later},5 WARNING [s4] agent.conversation_loop: API call failed (attempt 1/3) error_type=RateLimitError "
                 "thread=T provider=codex-q base_url=u model=m\n"
                 f"{later},6 INFO [s4] root: Rate-limit backoff level 0: cooldown 7200 s (120.0 min, backoff#1, provider reset)\n")
    assert set(recent_failures(lim, time.time() + 3600)) == {"codex-q"}, "a new shorter cooldown must count"
    job = os.path.join(home, "job"); os.makedirs(os.path.join(job, "logs"))   # only a scheduled job's refusal in the log
    with open(os.path.join(job, "logs", "agent.log"), "w") as fh:
        fh.write(f"{stamp},1 WARNING cron.scheduler: Job 'a1': primary provider resolve failed (auth: Codex provider quota "
                 "exhausted (429); retry after 10803s. Credentials are still valid.), trying fallback\n")
    assert set(recent_failures(job, time.time() + 2 * 3600)) == {"openai-codex"} and not recent_failures(job, time.time() + 4 * 3600)
    two_h = time.time() + 2 * 3600                          # an entitlement refusal outlasts FAIL_WINDOW, for the configured model only
    with open(os.path.join(home, "logs", "agent.log"), "a") as fh:
        fh.write("".join(f"{stamp},3 WARNING [x] agent.fallback_cooldown: Model entitlement rejection: this account is not entitled to "
                         f"{m} via {p}; treating it as unavailable for this session\n" for m, p in (("m1", "codex-y"), ("m-old", "codex-z"))))
    with open(os.path.join(home, "config.yaml"), "w") as fh:
        fh.write("model: {provider: codex-y, default: m1}\nfallback_providers: [{provider: codex-z, model: m-new}]\n")
    try:
        __import__("yaml")
    except ImportError:
        pass
    else:
        assert set(recent_failures(home, two_h)) == {"codex-y"} and not recent_failures(home, two_h + REJECT_WINDOW)
        assert used_up(profile_usage(home, fake({}), two_h)("codex-y"))
    os.remove(os.path.join(home, "config.yaml"))
    blocked = tempfile.mkdtemp()                            # account refused for billing: failing for REJECT_WINDOW
    os.makedirs(os.path.join(blocked, "logs"))
    with open(os.path.join(blocked, "logs", "agent.log"), "w") as fh:
        fh.write(f"{stamp},4 WARNING [x] agent.conversation_loop: API call failed (attempt 1/3, not retryable) error_type=X "
                 "provider=claude-sub base_url=process://x model=m summary=HTTP 403: upstream said: OAuth authentication is "
                 "currently not allowed for this organization.\n")
    assert set(recent_failures(blocked, two_h)) == {"claude-sub"} and not recent_failures(blocked, two_h + REJECT_WINDOW)
    os.replace(os.path.join(blocked, "logs", "agent.log"), os.path.join(blocked, "logs", "agent.log.2"))
    with open(os.path.join(blocked, "logs", "agent.log"), "w") as fh:     # rotated away: still counts
        fh.write("x\n" * 1000)
    assert set(recent_failures(blocked, two_h)) == {"claude-sub"}
    # billing refusal + live probe: paused while probes are refused, resumed once one answers (blind retries
    # every 4 h only failed again)
    BILLING_PROBES = os.path.join(blocked, "probes.json")   # never the machine's own probe record
    os.remove(os.path.join(blocked, "logs", "agent.log.2"))
    old = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 2 * PROBE_EVERY))
    with open(os.path.join(blocked, "logs", "agent.log"), "w") as fh:
        fh.write(f"{old},5 WARNING [x] agent.conversation_loop: API call failed (attempt 1/3, not retryable) provider=claude-sub "
                 "model=m summary=HTTP 403: Claude Code can't use your Claude subscription, usually because a payment is past due\n")
    assert _BLOCKED.match(f"{old},6 WARNING [x] agent.conversation_loop: API call failed (attempt 1/3, not retryable) "
                          "provider=nous model=m summary=HTTP 404: Model 'x' requires available credits. Your account balance")
    assert _BLOCKED.match(f"{old},7 WARNING [x] agent.conversation_loop: API call failed (attempt 1/3, not retryable) "
                          "provider=deepseek base_url=u model=m summary=HTTP 402: Insufficient Balance (request_id: 1)")
    empty = [_window("failing", 100, None)]
    dry = ["openai-codex", "deepseek", "claude-y"]              # the paid backup in the middle has no balance left
    assert run_allowed(dry, False, fake({"openai-codex": empty, "deepseek": empty, "claude": ok}), paid=True)[0]
    assert not run_allowed(dry, False, fake({"openai-codex": empty, "deepseek": empty, "claude": empty}), paid=True)[0]
    far, calls = time.time() + 2 * REJECT_WINDOW, []
    refuse = lambda p, h: calls.append(p) or False
    assert set(recent_failures(blocked, prober=refuse)) == {"claude-sub"} and calls == ["claude-sub"]
    assert set(recent_failures(blocked, far)) == {"claude-sub"}                  # still refused: no 4 h expiry
    assert set(recent_failures(blocked, prober=refuse)) == {"claude-sub"} and len(calls) == 1  # next probe waits PROBE_EVERY
    with open(BILLING_PROBES, "w") as fh:
        json.dump({"claude-sub": {"at": time.time() - PROBE_EVERY, "ok": False}}, fh)
    assert not recent_failures(blocked, prober=lambda p, h: True) and not recent_failures(blocked, far)  # answered: resume
    os.remove(BILLING_PROBES)
    unknown = lambda p, h: None                                                  # can't probe: the old 4 h rule
    assert set(recent_failures(blocked, prober=unknown)) == {"claude-sub"} and not recent_failures(blocked, far, unknown)
    assert not os.path.exists(BILLING_PROBES)
    try:
        __import__("yaml")
    except ImportError:
        pass
    else:   # an empty paid key whose refusal is no longer in the log: held until a probe answers, only where it is in the chain
        with open(os.path.join(blocked, "logs", "agent.log"), "w") as fh:
            fh.write("x\n")
        with open(BILLING_PROBES, "w") as fh:
            json.dump({"deepseek": {"at": time.time() - 2 * PROBE_EVERY, "ok": False}, "claude-sub": {"at": time.time(), "ok": False}}, fh)
        assert not recent_failures(blocked)                                          # no config: not in this chain
        with open(os.path.join(blocked, "config.yaml"), "w") as fh:
            fh.write("model: {provider: claude-sub, default: m}\nfallback_providers: [{provider: deepseek, model: d}]\n")
        assert set(recent_failures(blocked)) == {"deepseek"}                         # a subscription's old probe doesn't count
        assert set(recent_failures(blocked, prober=refuse)) == {"deepseek"} and calls[-1] == "deepseek"
        with open(BILLING_PROBES, "w") as fh:
            json.dump({"deepseek": {"at": time.time() - 2 * PROBE_EVERY, "ok": False}}, fh)
        assert not recent_failures(blocked, prober=lambda p, h: True) and not recent_failures(blocked)   # topped up
    BILLING_PROBES = os.path.join(HERMES_DIR, "quota-billing.json")
    __import__("shutil").rmtree(blocked)
    pu = profile_usage(home, fake({"claude": ok}))
    assert used_up(pu("openai-codex")) and not used_up(pu("claude-y"))
    assert not run_allowed(["claude-x", "openai-codex", "nous"], False, pu)[0]       # both failing here: pause before the third
    assert "failing in this profile" in describe(pu("openai-codex"))
    assert not caps(home)                                                      # no flags: caps follow auto mode
    with open(os.path.join(home, CAPS_FILE), "w") as fh:
        json.dump({"always_auto_caps": True}, fh)
    assert caps(home) and caps_always(home) and not auto_mode(home)            # permanent caps without auto mode
    fable = ["claude-subscription-directsdk-experimental", "openai-codex", "nous"]
    c75 = [_window("5-hour", 75, "2026-10-26T05:00:00+00:00"), _window("weekly", 30, None)]
    c50 = [_window("5-hour", 50, None), _window("weekly", 30, None)]
    w85 = [_window("5-hour", 20, None), _window("weekly", 85, None)]
    assert not run_allowed(fable, True, fake({"claude": c75, "openai-codex": ok}), ("claude",))[0]   # primary Claude capped
    assert not run_allowed(fable, True, fake({"claude": w85, "openai-codex": ok}), ("claude",))[0]   # weekly cap too
    assert run_allowed(fable, True, fake({"claude": c50, "openai-codex": ok}), ("claude",))[0]
    assert run_allowed(fable, True, fake({"claude": c75, "openai-codex": ok}))[0]                    # without cap_providers: old rule
    assert wrap_up(fable, True, fake({"claude": c62, "openai-codex": ok}), ("claude",))
    assert run_allowed(fable, False, fake({"claude": c75, "openai-codex": ok}), ("claude",))[0]      # caps off: no pause
    with open(os.path.join(home, CAPS_FILE), "w") as fh:
        json.dump({"always_auto_caps": True, "cap_providers": ["claude"]}, fh)
    assert cap_providers(home) == ("claude",)
    assert claude_code_allowed(False, fake({"claude": c71}))[0]
    assert active_index(c, fake({"openai-codex": outw})) == 1
    assert claude_windows_from_limits({"five_hour": {"utilization": 12, "resets_at": "x"}})[0]["used"] == 12.0
    assert claude_windows_from_limits({"five_hour": {"utilization": 0.5, "resets_at": "x"}})[0]["used"] == 50.0
    assert codex_from_snapshot_windows([{"label": "Session", "used_percent": 100.0}])[0]["label"] == "5-hour"
    exhausted_pool = {"credential_pool": {"openai-codex": [{"last_status": "exhausted", "last_error_reset_at": 2000.0}]}}
    assert pool_windows(exhausted_pool, 1000.0)[0]["used"] == 100.0
    assert pool_windows(exhausted_pool, 3000.0)[0]["used"] == 0.0
    assert chain(cfg={"model": {"provider": "a"}, "fallback_providers": [{"provider": "b"}, {"provider": "a"}]}) == ["a", "b"]
    machine_caps({"five_hour": 95, "weekly": 95, "all_modes": True, "wrap_margin": 3})    # a machine's own caps
    os.remove(os.path.join(home, CAPS_FILE))
    assert caps(home) and not auto_mode(home)                                 # all_modes: caps on with auto mode off
    w93 = [_window("5-hour", 10, None), _window("weekly", 93, None)]
    w96 = [_window("5-hour", 10, None), _window("weekly", 96, None)]
    assert run_allowed(c, caps(home), fake({"openai-codex": out5, "claude": w81}))[0]      # 81% weekly: keeps working
    assert not wrap_up(c, caps(home), fake({"openai-codex": out5, "claude": w81}))
    assert "work pauses at 95%" in wrap_up(c, caps(home), fake({"openai-codex": out5, "claude": w93}))
    assert not run_allowed(c, caps(home), fake({"openai-codex": out5, "claude": w96}))[0]  # stops at 95%
    assert claude_code_allowed(caps(home), fake({"claude": w93}))[0] and not claude_code_allowed(True, fake({"claude": w96}))[0]
    machine_caps({"five_hour": 95, "weekly": 95, "all_modes": True, "wrap_margin": 3, "track": ["claude"]})
    assert tracked("claude-subscription-directsdk-experimental") and not tracked("openai-codex")
    quiet = tempfile.mkdtemp()                                                   # a profile with no refusals logged
    __import__('atexit').register(__import__('shutil').rmtree, quiet, True)
    g = profile_usage(quiet, fake({"openai-codex": out5, "claude": w96}), models=[], prober=lambda *x: True)
    assert g("openai-codex") is None and used_up(g("openai-codex")) == []        # untracked ChatGPT: no handling
    assert run_allowed(c, caps(home), g)[0]                                      # ChatGPT not refused yet: runs
    fable97 = [_window("weekly", 50, None), dict(_window("Fable weekly", 97, None), model="fable")]
    assert not auto_cap("claude", fable97) and claude_code_allowed(True, fake({"claude": fable97}))[0]  # model limit: runs to 100%
    assert not wrap_up(c, True, fake({"openai-codex": out5, "claude": fable97}))
    fable100 = [_window("weekly", 50, None), dict(_window("Fable weekly", 100, None), model="fable")]
    assert not claude_code_allowed(False, fake({"claude": fable100}))[0]                              # used up: stops
    machine_caps({"track": []})
    assert TRACK is None and tracked("openai-codex")
    NO_CAPS = True
    machine_caps({})
    assert run_allowed(c, True, fake({"openai-codex": out5, "claude": w96}))[0] and not wrap_up(c, True, fake({"openai-codex": out5, "claude": w81}))
    _SEALED["deepseek_api_key"] = False
    assert not _paid_ahead(["openai-codex", "claude", "deepseek"], 2, True)  # no key sealed yet: stays paused
    _SEALED["deepseek_api_key"] = True
    assert _paid_ahead(["openai-codex", "claude", "deepseek"], 2, True) and not _paid_ahead(["openai-codex", "claude", "deepseek"], 2, False)
    _SEALED.clear()
    print("quota_lib selftest ok")


if __name__ == "__main__":
    selftest()
