#!/usr/bin/env python3
"""Issue digest (Hermes cron "issue digest", every 10 minutes, no LLM).

Puts every profile's problems in one place for the assistant:
- new WARNING / ERROR / CRITICAL lines of each profile's logs/errors.log,
- scheduled jobs whose last run failed,
- the VM self-check (run at most once an hour),
- issues agents report themselves with `report-issue "..."`.
Similar messages are grouped (numbers and ids replaced) and written to ~/agents/issues/open.md, newest
first. New errors, failed jobs, self-check problems and reported issues are printed, and Hermes posts that
text to the assistant's channel; warnings only go to the file. Messages matching a pattern in
~/agents/issues/known.txt (one regex per line, # comments) stay in the file, marked known, but never post.

Issues close by themselves: a log error or warning after QUIET seconds without recurring, a failed job once
its next run succeeds (or it's removed), a self-check problem once the hourly check no longer reports it.
Anything can be closed by hand: `issues resolve <id> "what fixed it"` (`issues` lists open ones). A closed
issue that comes back reopens and alerts again. Closed issues stay listed for KEEP_DAYS.

The assistant's "issue handler" job works the alerts: `issues pending` lists the ones it hasn't handled since they
(re)opened (stable text, so the job's monitor only wakes it for new ones), `issues show <id>` prints one in full, and
`issues handled <id> fixed|transient|asked|blocked "note"` records the outcome (an asked or blocked note
names who it waits on and the question, or says "No person needed: ..."). Fixed and transient resolve it,
except that an acknowledged, still-current cron self-check waits for a successful check or a new failed run.
Handled outcomes live in assistant-handled.json, a file this digest never writes, so the two can't overwrite each other.
"""
import contextlib
import datetime
import glob
import hashlib
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time

HOME = os.path.expanduser("~")
HERMES_DIR = os.path.join(HOME, ".hermes")
DIR = os.path.join(HOME, "agents", "issues")
STATE, KNOWN, REPORTED, OPEN = (os.path.join(DIR, n) for n in ("state.json", "known.txt", "reported.jsonl", "open.md"))
HANDLED = os.path.join(DIR, "assistant-handled.json")
OUTCOMES = ("fixed", "transient", "asked", "blocked")
KEEP_DAYS = 7
QUIET = 24 * 3600          # a log issue not seen this long counts as fixed
REPOST_AFTER = 24 * 3600   # an open issue quiet this long is posted again when it comes back
HEALTH_EVERY = 3600
MAX_READ = 2_000_000       # bytes read per file per run (also how far back the first run looks)
MAX_POST = 8
ESCALATE_AFTER = 30 * 60  # the issue handler (every 10 min) gets this long to fix or close a new alert before it's posted
# known-add refuses a pattern that would also hide one of these (real failures must always surface)
CANARIES = ("cron: Job 'x' failed: RuntimeError: boom", "self-check: disk / is 95% full",
            "report-issue: search is broken", "agent.conversation_loop: API call failed after 3 retries. HTTP 500",
            "gateway.run: Fatal discord adapter error (x)", "agent.tool_executor: Tool terminal returned error")
LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ (WARNING|ERROR|CRITICAL) (?:\[[^\]]*\] )?(\S+): (.*)")
ALERT = ("ERROR", "CRITICAL", "JOB", "CHECK", "REPORTED")
# Errors that are just a provider limit being hit (owner: not issues). Claude reports its usage limit as a
# rate limit. Only log lines and failed-job errors are filtered; agents' own reports and the self-check never are.
QUOTA = re.compile(r"\b(429|402)\b|rate.?limit|RateLimitError|usage.?limit|insufficient_quota|quota (exceeded|exhausted|reached)|"
                   r"out of capacity|free-models-per-day|requires? (more )?credits|payment error|session limit|weekly limit|"
                   r"limit reached|limit has been reached|requires available credits|insufficient_credits|balance is too low|"
                   r"refused for billing|credential pool is exhausted|every entry in cooldown", re.I)
JOB_FAILED = ("error", "delivery_failed", "blocked_config")   # Hermes cron last_status values that need a look


def profiles():
    yield "default", HERMES_DIR
    for home in sorted(glob.glob(os.path.join(HERMES_DIR, "profiles", "*"))):
        if os.path.isfile(os.path.join(home, "config.yaml")):
            yield os.path.basename(home), home


HOME_SUFFIX = re.compile(r"__home_[0-9a-f]{8,}$")


def normalize(msg):
    m = re.sub(r"^(Tool \S+ returned error).*", r"\1", msg)  # agents handle their own tool errors: one group per tool
    m = re.sub(r"/home/[^/\s]+", "~", m)
    m = re.sub(r"[0-9a-f]{8}-[0-9a-f-]{27}|\b[0-9a-f]*\d[0-9a-f]*[a-f][0-9a-f]*\b|\b[0-9a-f]*[a-f][0-9a-f]*\d[0-9a-f]*\b", "#", m)
    return re.sub(r"\d+(\.\d+)?", "N", m)[:200]


def issue_id(key):
    return hashlib.sha1(key.encode()).hexdigest()[:6]


def read_new(path, offsets):
    """Lines appended since the last run (whole lines only)."""
    try:
        st = os.stat(path)
    except OSError:
        return []
    ino, pos = offsets.get(path, (st.st_ino, 0))
    if ino != st.st_ino or pos > st.st_size:
        pos = 0  # shortcut: lines written just before a rotation are missed; fine for a digest
    pos = max(pos, st.st_size - MAX_READ)
    with open(path, "rb") as fh:
        fh.seek(pos)
        data = fh.read()
    cut = data.rfind(b"\n") + 1
    offsets[path] = (st.st_ino, pos + cut)
    return data[:cut].decode("utf-8", "replace").splitlines()


def health_script():
    found = glob.glob(os.path.join(HERMES_DIR, "scripts", "agent*-health.sh")) + \
        glob.glob(os.path.join(HERMES_DIR, "profiles", "*", "scripts", "agent*-health.sh"))
    return found[0] if found else None


def load_jobs():
    """{(profile, job id): job} for every profile's cron jobs."""
    jobs = {}
    for name, home in profiles():
        try:
            with open(os.path.join(home, "cron", "jobs.json")) as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        for job in data.get("jobs", []) if isinstance(data, dict) else data:
            jobs[(name, job.get("id"))] = job
    return jobs


def job_events(state, now, jobs):
    """Failed scheduled runs, once each. delivery_failed counts: the run worked but its output never reached anyone,
    and Hermes leaves failure_streak at 0 for it."""
    for (name, job_id), job in jobs.items():
        status = job.get("last_status")
        if status in JOB_FAILED and job.get("last_run_at"):
            run = job["last_run_at"]
            if state.setdefault("job_runs", {}).get(f"{name}:{job_id}") == run:
                continue  # this failed run is already counted
            state["job_runs"][f"{name}:{job_id}"] = run
            err = str((job.get("last_delivery_error") if status == "delivery_failed" else job.get("last_error")) or "")
            if QUOTA.search(err):
                continue  # the job died on a provider limit: the quota governor handles that, not an issue
            what = "ran but its delivery failed" if status == "delivery_failed" else f"failed ({status})"
            msg = f"scheduled job '{job.get('name', job_id)}' ({job_id}) {what}: {err[:300]}"
            yield f"JOB|{name}|{job_id}|{normalize(err)}", "JOB", "cron", name, msg, now


HANDOFF = os.path.join(HOME, "agents", "HANDOFF.md")
DUE = re.compile(r"^\s*- due (\d{4}-\d{2}-\d{2}): (.+)$")


def due_events(now, path=HANDOFF):
    """HANDOFF.md lines "- due YYYY-MM-DD: <task>" become an issue on that date, so the issue handler does the
    task instead of it depending on someone remembering. The task text says to delete the line when done; a line
    left in place after its issue is resolved reopens it."""
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except OSError:
        return
    today = time.strftime("%Y-%m-%d", time.localtime(now))
    for line in lines:
        m = DUE.match(line)
        if m and m.group(1) <= today:
            yield (f"REPORTED|handoff|{m.group(1)}|{normalize(m.group(2))}", "REPORTED", "handoff", "default",
                   f"due {m.group(1)} (HANDOFF.md): {m.group(2)}", now)


def reported_at(report, now):
    try:
        return min(now, datetime.datetime.fromisoformat(report["time"]).timestamp())
    except (KeyError, TypeError, ValueError):
        return now


BOARD = os.path.join(HERMES_DIR, "kanban.db")


def already_resumed(text, since, board=BOARD):
    """True for a report "admin: unblock t_X ..." whose card is no longer parked, or was unblocked after the report:
    nothing is left to do (nearly half of such reports, and each cost the issue handler a model run)."""
    m = re.match(r"\s*admin: ?unblock (t_[0-9a-f]{8})\b", text)
    if not m or not os.path.exists(board):
        return False
    try:
        with contextlib.closing(sqlite3.connect(f"file:{board}?mode=ro", uri=True, timeout=5)) as db:
            row = db.execute("SELECT status, EXISTS(SELECT 1 FROM task_events WHERE task_id = tasks.id AND kind = 'unblocked' "
                             "AND created_at >= ?) FROM tasks WHERE id = ?", (int(since), m[1])).fetchone()
    except sqlite3.Error:
        return False   # unreadable board: the handler looks
    return bool(row and (row[1] or row[0] in ("ready", "running", "done", "archived")))


def collect(state, now, jobs):
    """Yield (key, level, source, profile, message, when) for everything seen since the last run."""
    offsets = state.setdefault("offsets", {})
    cutoff = now - KEEP_DAYS * 86400
    for name, home in profiles():
        for line in read_new(os.path.join(home, "logs", "errors.log"), offsets):
            m = LINE.match(line)
            if not m:
                continue
            when = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
            if when >= cutoff and not QUOTA.search(m.group(4)):
                level, source, msg = m.group(2), m.group(3), m.group(4)
                # a plugin loaded once per profile logs as <plugin>__home_<hash>: one issue, not one per profile
                source = HOME_SUFFIX.sub("", source)
                yield f"{level}|{source}|{normalize(msg)}", level, source, name, msg, when
    yield from job_events(state, now, jobs)
    yield from due_events(now)
    for line in read_new(REPORTED, offsets):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        yield f"REPORTED|{r.get('profile')}|{normalize(r.get('text', ''))}", "REPORTED", "report-issue", r.get("profile", "?"), r.get("text", ""), reported_at(r, now)
    script = health_script()
    if script and now - state.get("health_at", 0) >= HEALTH_EVERY:
        state["health_at"] = now
        try:
            out = subprocess.run(["bash", script], capture_output=True, text=True, timeout=300).stdout
        except (OSError, subprocess.SubprocessError) as exc:
            out = f"- self-check could not run: {exc}"
        state["health_keys"] = []
        for line in out.splitlines():
            if line.startswith("- "):
                msg = line[2:].strip()
                prof = msg.split(":", 1)[0] if re.match(r"^[\w.-]+: ", msg) else "vm"
                state["health_keys"].append(f"CHECK|{normalize(msg)}")
                yield f"CHECK|{normalize(msg)}", "CHECK", "self-check", prof, msg, now


# Printed at every planned gateway restart (multiplexed host notice; sessions paused while the runtime drains).
DEFAULT_KNOWN = (r"^gateway\.run: --replace target PID [0-9]+ is the host gateway serving",
                 r"^gateway\.session_authority: Session \S+ paused: runtime_draining",
                 # the optional JS-dialog watcher gave up attaching to a slow page within 10 s; the browser call carries on
                 # (non-fatal by design). Only the empty-message timeout form: a crash with error text still surfaces.
                 r"^tools\.browser_supervisor: CDP supervisor \S+ crashed: $",
                 # restart noise: a worker's pipe closes when the gateway stops; a missed cron slot is re-run by itself
                 r"^gateway\.session_managed_worker: Managed worker lost: EOFError$",
                 r"^cron\.jobs: Job .* was taken off the schedule but never claimed \(scheduler stopped before dispatch\); restoring it",
                 # first strikes and retries that recover on their own; a second strike or a final failure still surfaces
                 r"^hermes_plugins\.platforms__discord\.adapter: \[Discord\] Discord Gateway WebSocket unhealthy \(\w+, 1/2\)",
                 r"^agent\.codex_runtime: Codex zero-event retry \(attempt 1/2\)",
                 r"^agent\.chat_completion_helpers: Streaming failed before delivery: Incomplete upstream response",
                 r"^agent\.chat_completion_helpers: Fallback skip: chain entry \S+ resolves to the same backend as the current one",
                 r"^agent\.conversation_loop: Thinking block signature recovery: suppressed rejected Anthropic replay blocks",
                 r"^agent\.relay_runtime: Skipping Relay instrumentation for concurrent Hermes turn",
                 # a Kanban card's workspace was cleaned up after it finished; voice is optional
                 r"^agent\.runtime_cwd: (TERMINAL_CWD|configured working directory) does not exist: \S*/\.hermes/kanban/workspaces/",
                 r"^hermes_plugins\.platforms__discord\.adapter: Opus codec not found",
                 # Hermes's optional per-turn file checkpoint failing its `git add -A` (nested repos, files deleted mid-add,
                 # a scratch folder already gone): the turn itself carries on and nothing is lost
                 r"^tools\.checkpoint_manager: Git command (?:failed|skipped): \S*git add -A",
                 # gateway stop/restart teardown race (upstream #94736): Hermes reopens the state.db connection itself
                 r"^hermes_state: state\.db connection for \S+ was closed while a read was still in flight — reopening",
                 # Only the observed Supabase reconnect notices; leave other MCP servers visible.
                 r"^tools\.mcp_tool: MCP server 'supabase'( keepalive failed, triggering reconnect|: connection marked suspect|: revived)",
                 r"^mcp\.client\.streamable_http: Session termination failed: 50[23]")


def known_patterns():
    try:
        lines = open(KNOWN).read().splitlines()
    except OSError:
        lines = []
    lines = [*DEFAULT_KNOWN, *lines]
    out = []
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#"):
            try:
                out.append(re.compile(line))
            except re.error:
                pass
    return out


def auto_resolve(issues, state, now, jobs):
    """Close open issues whose cause is gone."""
    health_ran = state.get("health_at") == now
    for key, r in issues.items():
        if r.get("resolved_at"):
            continue
        why = None
        if r["level"] == "JOB":
            _, prof, job_id = key.split("|")[:3]
            job = jobs.get((prof, job_id))
            if job is None:
                why = "job removed"
            elif job.get("last_status") == "ok":
                why = "job's next run succeeded"
            elif job.get("paused_at") or job.get("state") == "paused" or not job.get("enabled", True):
                why = "job paused"
        elif r["level"] == "CHECK":
            if health_ran and key not in state.get("health_keys", []):
                why = "self-check passes"
        elif r["level"] == "REPORTED":
            if already_resumed(r.get("sample", ""), r["last"]):
                why = "the card has already resumed"
        elif now - r["last"] > QUIET:
            why = f"quiet for {QUIET // 3600} h (not verified fixed)"   # silence is not proof of a repair
        if why:
            r.pop("transient_cron_run", None)
            r.update(resolved_at=now, resolved_how=why)


CRON_CHECK = re.compile(
    r"^([\w.-]+): scheduled job '.+' \(([^() ]+)\) "
    r"(?:failing: ([\w-]+), (\d+) in a row|last run (delivery_failed|blocked_config):)"
)


def cron_check_occurrence(message, jobs, observed_at):
    match = CRON_CHECK.match(message)
    if not match:
        return None
    profile, job_id, failed_status, streak, other_status = match.groups()
    job = jobs.get((profile, job_id), {})
    status = failed_status or other_status
    run = job.get("last_run_at")
    if not run or job.get("last_status") != status or (streak and job.get("failure_streak") != int(streak)):
        return None
    try:
        timestamp = datetime.datetime.fromisoformat(run)
        if timestamp.tzinfo is None or timestamp.timestamp() > observed_at:
            return None  # don't acknowledge a newer occurrence this check did not see
    except (TypeError, ValueError, OverflowError, OSError):
        return None
    return [profile, job_id, status, run]


def apply_handled_resolution(rec, outcome, note, jobs, now):
    if outcome not in ("fixed", "transient"):
        return
    run = (cron_check_occurrence(rec["sample"], jobs, rec["last"])
           if outcome == "transient" and rec["level"] == "CHECK" and not rec.get("resolved_at") else None)
    if run:
        rec["transient_cron_run"] = run
        return  # still visible as open; only this occurrence was acknowledged
    rec.pop("transient_cron_run", None)
    rec.update(resolved_at=now, resolved_how=f"assistant ({outcome}): " + (note or outcome))


def update(state, items, known, now, first_run, jobs=None):
    """Merge new items into state['issues'], close fixed ones; return the lines to post."""
    issues = state.setdefault("issues", {})
    candidates = []
    for key, level, source, profile, msg, when in items:
        rec = issues.get(key)
        reopened = bool(rec and rec.get("resolved_at") and when > rec["resolved_at"])
        ack = rec.get("transient_cron_run") if rec else None
        if ack and when > rec["last"]:
            current = cron_check_occurrence(msg, jobs or {}, when)
            if current != ack:
                reopened = True  # new occurrence or insufficient evidence to treat it as the old one
                rec.pop("transient_cron_run", None)
        if (rec is None or reopened or when - rec["last"] > REPOST_AFTER) and level in ALERT and not first_run:
            candidates.append(key)
        if rec is None:
            rec = issues[key] = {"level": level, "source": source, "profiles": [], "count": 0, "first": when}
        if reopened:
            rec.pop("resolved_at", None)
            rec.pop("resolved_how", None)
            rec["reopened"] = rec.get("reopened", 0) + 1
        rec.update(last=max(when, rec.get("last", when)), sample=msg[:500], id=issue_id(key))
        rec["count"] += 1
        if profile not in rec["profiles"]:
            rec["profiles"].append(profile)
    auto_resolve(issues, state, now, jobs or {})
    for key in [k for k, r in issues.items() if max(r["last"], r.get("resolved_at", 0)) < now - KEEP_DAYS * 86400]:
        del issues[key]
    for k, r in issues.items():  # re-checked every run, so edits to known.txt apply to old issues too
        r["known"] = any(p.search(f"{r['source']}: {r['sample']}") for p in known)
        r.setdefault("id", issue_id(k))
    post = [issues[k] for k in dict.fromkeys(candidates) if k in issues and not issues[k]["known"] and not issues[k].get("resolved_at")]
    for r in post:  # new or back again: the handler gets ESCALATE_AFTER before escalate() posts it
        r["alert_at"] = now
        r.pop("escalated", None)
    return [f"- `{r['id']}` {', '.join(r['profiles'])} · {r['level']}{' (back again)' if r.get('reopened') else ''} "
            f"{r['source']}: {r['sample'][:220]}" for r in post]


def escalate(state, handled, now):
    """Lines for alerts still open, unknown and unhandled ESCALATE_AFTER after they (re)opened; each is decided once."""
    out = []
    for r in state.get("issues", {}).values():
        if not r.get("alert_at") or r.get("escalated") or now - r["alert_at"] < ESCALATE_AFTER:
            continue
        r["escalated"] = now
        h = handled.get(r.get("id"))
        if r.get("resolved_at") or r.get("known") or covers(h, r):
            continue  # closed, known, or the handler dealt with it (it tells the owner itself when they're needed)
        out.append(f"- `{r['id']}` {', '.join(r['profiles'])} · {r['level']}{' (back again)' if r.get('reopened') else ''} "
                   f"{r['source']}: {r['sample'][:220]}")
    return out


def known_add(r, pattern, why, paths):
    """Validate and append a known.txt pattern that retires this issue's message class; returns an error or ''."""
    if r["level"] in ("JOB", "CHECK", "REPORTED"):
        return "failed jobs, self-check problems and agent reports can't be made known; fix or resolve them instead"
    if not pattern.startswith("^" + re.escape(r["source"]) + ": "):
        return f"anchor the pattern to the source: start it with ^{re.escape(r['source'])}: "
    try:
        rx = re.compile(pattern)
    except re.error as e:
        return f"bad regex: {e}"
    if not rx.search(f"{r['source']}: {r['sample']}"):
        return "the pattern doesn't match this issue's message"
    hit = [c for c in CANARIES if rx.search(c)]
    if hit or len(pattern) < len(r["source"]) + 12:
        return f"too broad (would hide: {hit[0] if hit else 'most messages from this source'})"
    line = f"# {why} (issue handler, {datetime.date.today()}, issue {r['id']})\n{pattern}\n"
    for p in paths:
        if os.path.exists(p) or p == paths[0]:  # the live list always; the template only where it exists
            old = open(p).read() if os.path.exists(p) else ""
            if pattern not in old.splitlines():
                write_atomic(p, old.rstrip("\n") + "\n" + line)
    return ""


def load_handled():
    try:
        with open(HANDLED) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def covers(h, r):
    """Whether handled note h is about this occurrence of r. A record is deleted after KEEP_DAYS and starts again at
    reopened 0 when the message returns; a note older than the record's first sighting is about the earlier one."""
    if not h or h.get("reopened", 0) < r.get("reopened", 0):
        return False
    ts = h.get("ts")
    if ts is None and h.get("at"):  # older notes have only "MM-DD HH:MM"
        now = datetime.datetime.now()
        try:
            at = datetime.datetime.strptime(f"{now.year}-{h['at']}", "%Y-%m-%d %H:%M")
            if at > now + datetime.timedelta(days=1):
                at = at.replace(year=now.year - 1)
            ts = at.timestamp()
        except ValueError:
            return True
    return ts is None or ts + 60 >= r.get("first", 0)


def pending(state, handled):
    """Open alert-level issues the assistant hasn't handled since they last (re)opened; stable text for the monitor."""
    out = []
    for key, r in sorted(state.get("issues", {}).items(), key=lambda kv: kv[1].get("id", "")):
        if r.get("resolved_at") or r.get("known") or r["level"] not in ALERT:
            continue
        h = handled.get(r.get("id"))
        if covers(h, r):
            continue
        # attention answers most wake requests within 5 minutes without a model; what is left comes here
        if "admin: unblock t_" in str(r.get("sample")) and (time.time() - r.get("last", 0) < 420
                                                            or already_resumed(r["sample"], r["last"])):
            continue
        out.append(f"{r.get('id')} | {r['level']} | {', '.join(sorted(r['profiles']))} | {key.split('|', 1)[-1][:300]}")
    return out


def stamp(t):
    return datetime.datetime.fromtimestamp(t).strftime("%m-%d %H:%M")


def render(state, now):
    issues = sorted(state.get("issues", {}).values(), key=lambda r: -r["last"])
    open_ = [r for r in issues if not r.get("resolved_at") and not r.get("known")]
    handled = load_handled()
    groups = [("Needs attention (errors, failed jobs, self-check, reported by agents)", [r for r in open_ if r["level"] in ALERT]),
              ("Warnings", [r for r in open_ if r["level"] not in ALERT]),
              (f"Resolved (last {KEEP_DAYS} days)", sorted([r for r in issues if r.get("resolved_at") and not r.get("known")],
                                                           key=lambda r: -r["resolved_at"])),
              ("Known (matched known.txt, never posted)", [r for r in issues if r.get("known")])]
    out = [f"# Issues on {socket.gethostname()}", "",
           f"Updated {datetime.datetime.fromtimestamp(now):%Y-%m-%d %H:%M} by the \"issue digest\" job (every 10 minutes). "
           f"Every profile's warnings and errors from the last {KEEP_DAYS} days, newest first; similar messages are grouped "
           f"and the message shown is the latest one. Issues close by themselves (log issues after {QUIET // 3600} h "
           "without recurring, failed jobs when the next run succeeds, self-check problems when the check passes); close "
           "one by hand with `issues resolve <id> \"what fixed it\"`. A closed issue that comes back reopens. For harmless "
           "messages, add a regex with a `#` comment above it to ~/agents/issues/known.txt (matched against `source: message`)."]
    for title, rows in groups:
        out += ["", f"## {title} ({len(rows)})", ""]
        if not rows:
            out.append("None.")
            continue
        resolved = title.startswith("Resolved")
        out += ["| Id | Last seen | First seen | Count | Profiles | Level | Source | " + ("Resolved | " if resolved else "") + "Latest message |",
                "|---|---|---|---|---|---|---|" + ("---|" if resolved else "") + "---|"]
        for r in rows:
            h = handled.get(r.get("id")) if not resolved else None
            note = f"[assistant: {h['outcome']}] " if covers(h, r) else ""
            msg = note + r["sample"].replace("|", "\\|").replace("\n", " ")[:300]
            how = f"{stamp(r['resolved_at'])}: {r.get('resolved_how', '')} | ".replace("\n", " ") if resolved else ""
            out.append(f"| {r.get('id', '')} | {stamp(r['last'])} | {stamp(r['first'])} | {r['count']} | {', '.join(r['profiles'])} | "
                       f"{r['level']} | {r['source']} | {how}{msg} |")
    return "\n".join(out) + "\n"


def write_atomic(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        fh.write(text)
    os.replace(tmp, path)


def load_state():
    try:
        with open(STATE) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def main():
    os.makedirs(DIR, exist_ok=True)
    now = time.time()
    state = load_state()
    first_run = not state
    jobs = load_jobs()
    update(state, list(collect(state, now, jobs)), known_patterns(), now, first_run, jobs)  # marks new alerts
    lines = escalate(state, load_handled(), now)
    write_atomic(STATE, json.dumps(state))
    write_atomic(OPEN, render(state, now))
    if lines:
        more = f"\n…and {len(lines) - MAX_POST} more." if len(lines) > MAX_POST else ""
        print(f"🔎 Issues the issue handler couldn't close within {ESCALATE_AFTER // 60} minutes (full list: "
              "~/agents/issues/open.md; close one with `issues resolve <id> \"note\"`)\n" + "\n".join(lines[:MAX_POST]) + more)


def note_problem(outcome, note):
    """An asked or blocked issue lands in a person's inbox, so its note must hold the question or say nobody is needed.
    Notes with neither put status updates in the owner's list as if they were questions."""
    if outcome in ("asked", "blocked") and not re.search(r"\bAsk:\s*\S|\bWaiting on \w", note) \
            and not re.match(r"No person needed\b", note):
        return ('start the note with "Waiting on <who> for <what>. Ask: <one question> Why: <one sentence>", '
                'or with "No person needed: <what happens next and when>"')
    return None


def cli(args):
    """issues [list] | issues resolve <id> [note] | issues reopen <id> | issues pending | issues show <id>
issues handled <id> fixed|transient|asked|blocked <note>
issues known-add <id> '<regex anchored as ^source: ...>' <why>"""
    if args[:1] in (["--help"], ["-h"], ["help"]):
        print(cli.__doc__)   # a usage request is not an error (the issue handler asked 38 times in 4 days)
        return
    state = load_state()
    issues = state.get("issues", {})
    if args[:1] == ["pending"]:
        lines = pending(state, load_handled())
        if lines:
            print("\n".join(lines))
        return
    if args[:1] == ["known-add"] and len(args) >= 4:
        match = [r for r in issues.values() if r.get("id") == args[1]]
        if not match:
            sys.exit(f"no issue with id {args[1]} (see `issues list`)")
        err = known_add(match[0], args[2], " ".join(args[3:]),
                        (KNOWN, os.path.join(HOME, "agents", "src", "issues", "known.txt")))
        if err:
            sys.exit("known-add refused: " + err)
        match[0].update(known=True, resolved_at=time.time(), resolved_how="known-add: " + " ".join(args[3:]))
        write_atomic(STATE, json.dumps(state))
        write_atomic(OPEN, render(state, time.time()))
        print(f"known {match[0]['id']}: added to known.txt and closed")
        return
    if args[:1] in (["show"], ["handled"]) and len(args) >= 2:
        match = [r for r in issues.values() if r.get("id") == args[1]]
        if not match:
            sys.exit(f"no issue with id {args[1]} (see `issues list`)")
        r = match[0]
        handled = load_handled()
        if args[0] == "show":
            print(json.dumps({**r, "first": stamp(r["first"]), "last": stamp(r["last"]),
                              "assistant": handled.get(r["id"])}, indent=1, default=str))
            return
        if len(args) < 3 or args[2] not in OUTCOMES:
            sys.exit("issues handled <id> " + "|".join(OUTCOMES) + ' "note"')
        problem = note_problem(args[2], " ".join(args[3:]))
        if problem:
            sys.exit(f"not recorded: {problem}")
        handled[r["id"]] = {"outcome": args[2], "note": " ".join(args[3:]), "at": stamp(time.time()), "ts": time.time(),
                            "reopened": r.get("reopened", 0)}
        write_atomic(HANDLED, json.dumps(handled, indent=1))
        if args[2] in ("fixed", "transient"):
            jobs = load_jobs() if args[2] == "transient" and r["level"] == "CHECK" else {}
            apply_handled_resolution(r, args[2], " ".join(args[3:]), jobs, time.time())
            write_atomic(STATE, json.dumps(state))
        write_atomic(OPEN, render(state, time.time()))
        print(f"handled {r['id']} ({args[2]}): {r['sample'][:120]}")
        return
    if not args or args[0] == "list":
        rows = sorted((r for r in issues.values() if not r.get("resolved_at") and not r.get("known")), key=lambda r: -r["last"])
        for r in rows:
            print(f"{r.get('id')}  {stamp(r['last'])}  {r['level']:8} {', '.join(r['profiles'])}: {r['sample'][:150]}")
        print(f"{len(rows)} open issue(s); full list in {OPEN}")
        return
    if args[0] in ("resolve", "reopen") and len(args) >= 2:
        match = [r for r in issues.values() if r.get("id") == args[1]]
        if not match:
            sys.exit(f"no issue with id {args[1]} (see `issues list`)")
        r = match[0]
        r.pop("transient_cron_run", None)
        if args[0] == "resolve":
            r.update(resolved_at=time.time(), resolved_how="by hand: " + (" ".join(args[2:]) or "fixed"))
        else:
            r.pop("resolved_at", None)
            r.pop("resolved_how", None)
        write_atomic(STATE, json.dumps(state))
        write_atomic(OPEN, render(state, time.time()))
        print(f"{args[0]}d {r['id']}: {r['sample'][:120]}")
        return
    sys.exit(cli.__doc__)


def selftest():
    assert note_problem("blocked", "Consolidated under the same card; no verdict exists.")
    assert note_problem("asked", "")
    assert not note_problem("asked", "Waiting on Sam for a yes. Ask: May we edit the post? Why: It lacks the link.")
    assert not note_problem("blocked", "No person needed: the next run retries at 18:00.")
    assert not note_problem("fixed", "restarted it")
    assert HOME_SUFFIX.sub("", "hermes_plugins.ops_core__home_0123456789ab") == "hermes_plugins.ops_core"
    assert HOME_SUFFIX.sub("", "hermes_plugins.ops_core") == "hermes_plugins.ops_core"
    ck = "tools.checkpoint_manager: Git command failed: /usr/bin/git add -A -- . (rc=128) stderr=error: "
    assert any(re.search(p, ck + "sub/repo does not have a commit checked out") for p in DEFAULT_KNOWN)
    assert any(re.search(p, ck + "unable to stat 'x.tmp': No such file or directory") for p in DEFAULT_KNOWN)
    assert any(re.search(p, ck + "warning: adding embedded git repository: evidence-checkout") for p in DEFAULT_KNOWN)
    assert any(re.search(p, "tools.checkpoint_manager: Git command skipped: git add -A (working directory not found: /x)") for p in DEFAULT_KNOWN)
    assert any(re.search(p, "hermes_state: state.db connection for /h/.hermes/state.db was closed while a read was still in "
                            "flight — reopening (teardown/worker race, #94736)") for p in DEFAULT_KNOWN)
    assert any(re.search(p, "tools.mcp_tool: MCP server 'supabase' keepalive failed, triggering reconnect") for p in DEFAULT_KNOWN)
    assert not any(re.search(p, "tools.mcp_tool: MCP server 'cloudflare': connection marked suspect "
                                "(reconnect tore down 1 in-flight call(s))") for p in DEFAULT_KNOWN)
    assert not any(re.search(p, "tools.mcp_tool: MCP server 'cloudflare' keepalive failed, triggering reconnect "
                                "(state: connected → degraded): HTTPStatusError: 401 Unauthorized") for p in DEFAULT_KNOWN)
    assert not any(re.search(p, "tools.mcp_tool: MCP server 'supabase' hit a permanent error, parking without retries")
                   for p in DEFAULT_KNOWN)
    assert not any(re.search(p, "tools.checkpoint_manager: Git command failed: /usr/bin/git commit -m x") for p in DEFAULT_KNOWN)
    assert normalize("Session 3fa9c1d2e4 paused after 12.5s") == "Session # paused after Ns"
    assert normalize("profile jobs failed") == "profile jobs failed"
    assert normalize('Tool terminal returned error (3s): {"output": "x"}') == "Tool terminal returned error"
    m = LINE.match("2026-10-25 01:32:20,123 ERROR [local-ab12cd34] agent.chat: Streaming failed: status 502")
    assert m and m.group(2) == "ERROR" and m.group(3) == "agent.chat", m
    for q in ("API call failed after 3 retries. HTTP 429: Rate limit exceeded: free-models-per-day | provider=openrouter",
              "error_type=ClaudeAPIError: This request would exceed your account's rate limit",
              "HTTP 429: The usage limit has been reached | provider=openai-codex", "Model 'x' requires more credits (402)",
              "HTTP 404: Model 'deepseek/x' requires available credits. Your account balance is too low",
              "Fallback skip: nous/x credential pool is exhausted (every entry in cooldown)"):
        assert QUOTA.search(q), q
    for q in ("quota-status --gate failed: No module named 'yaml'", "Discord Gateway WebSocket transport closed"):
        assert not QUOTA.search(q), q
    known = [re.compile(r"plugins: Failed to parse")]
    now = 1_800_000_000.0
    s = {}
    item = ("ERROR|x|boom", "ERROR", "x", "jobs", "boom 1", now)
    assert update(s, [item], known, now, True) == []                       # first run seeds silently
    assert update(s, [item], known, now, False) == []                      # already known issue: not reposted
    assert update(s, [item[:5] + (now + REPOST_AFTER + 1,)], known, now + REPOST_AFTER + 1, False)   # back after a quiet day
    warn = ("WARNING|y|w", "WARNING", "y", "tools", "w", now)
    assert update(s, [warn], known, now, False) == []                      # warnings only go to the file
    k = ("ERROR|hermes_cli.plugins|p", "ERROR", "hermes_cli.plugins", "project", "Failed to parse plugin.json", now)
    assert update(s, [k], known, now, False) == [] and s["issues"]["ERROR|hermes_cli.plugins|p"]["known"]
    assert "| jobs | ERROR | x |" in render(s, now)
    # auto-resolve: a quiet log error closes, a failed job closes once it runs ok, a self-check item once the check passes
    later = now + REPOST_AFTER + QUIET + 10
    update(s, [], known, later, False)
    assert s["issues"]["ERROR|x|boom"]["resolved_at"] == later and "Resolved" in render(s, later)
    back = update(s, [item[:5] + (later + 5,)], known, later + 5, False)  # it comes back: reopened and posted
    assert back and "back again" in back[0] and not s["issues"]["ERROR|x|boom"].get("resolved_at")
    job = ("JOB|acme|j1|boom", "JOB", "cron", "acme", "scheduled job 'report' failed", now)
    update(s, [job], known, now, False, {("acme", "j1"): {"last_status": "error"}})
    assert not s["issues"]["JOB|acme|j1|boom"].get("resolved_at")
    update(s, [], known, now + 60, False, {("acme", "j1"): {"last_status": "ok"}})
    assert s["issues"]["JOB|acme|j1|boom"]["resolved_how"] == "job's next run succeeded"
    # a run whose delivery failed is an issue too (failure_streak stays 0), reported once per run
    dj = {("arch", "d1"): {"name": "drift report", "last_status": "delivery_failed", "last_run_at": "r1", "failure_streak": 0,
                           "last_delivery_error": "platform 'discord' not configured/enabled"}}
    ev = list(job_events({}, now, dj))
    assert len(ev) == 1 and "delivery failed" in ev[0][4] and "not configured" in ev[0][4], ev
    st2 = {}
    assert list(job_events(st2, now, dj)) and not list(job_events(st2, now, dj))
    chk = ("CHECK|disk", "CHECK", "self-check", "vm", "disk / is 90% full", now)
    s["health_at"], s["health_keys"] = now, ["CHECK|disk"]
    update(s, [chk], known, now, False)
    s["health_at"], s["health_keys"] = now + 3600, []
    update(s, [], known, now + 3600, False)
    assert s["issues"]["CHECK|disk"]["resolved_how"] == "self-check passes"
    # Acknowledging an older cron failure must not keep reopening that same occurrence.
    for status, suffix, fields in (
        ("error", "failing: error, 2 in a row", {"failure_streak": 2}),
        ("delivery_failed", "last run delivery_failed: DNS lookup failed", {}),
    ):
        msg = f"acme: scheduled job 'demo' (j1) {suffix}"
        key = f"CHECK|{normalize(msg)}"
        item = (key, "CHECK", "self-check", "acme", msg, now)
        snapshot = {("acme", "j1"): {"last_status": status, "last_run_at": "2026-12-22T10:00:00+02:00", **fields}}
        state = {"health_at": now, "health_keys": [key]}
        update(state, [item], known, now, False, snapshot)
        rec = state["issues"][key]
        apply_handled_resolution(rec, "transient", "network recovered", snapshot, now + 1)
        assert not rec.get("resolved_at")
        handled = {rec["id"]: {"outcome": "transient", "reopened": 0}}
        state["health_at"] = now + 3600
        assert not update(state, [item[:5] + (now + 3600,)], known, now + 3600, False, snapshot)
        assert not pending(state, handled)
        snapshot[("acme", "j1")]["last_run_at"] = "2026-12-22T11:00:00+02:00"
        assert cron_check_occurrence(msg, snapshot, 0) is None  # check predates the snapshot's run
        state["health_at"] = now + 7200
        assert update(state, [item[:5] + (now + 7200,)], known, now + 7200, False, snapshot)
        assert pending(state, handled)
        state.update(health_at=now + 10800, health_keys=[])
        update(state, [], known, now + 10800, False, snapshot)
        assert rec["resolved_how"] == "self-check passes"
    for outcome in ("fixed", "transient"):
        other = {"level": "CHECK", "sample": "disk / is 90% full", "last": now}
        apply_handled_resolution(other, outcome, "verified", {}, now + 1)
        assert other["resolved_at"] == now + 1
    rep = ("REPORTED|tools|x", "REPORTED", "report-issue", "tools", "search broken", now)
    update(s, [rep], known, now, False)
    update(s, [], known, now + 3 * 86400, False)
    assert not s["issues"]["REPORTED|tools|x"].get("resolved_at")      # reported issues close only by hand
    with tempfile.TemporaryDirectory() as d:                             # an unblock request for a card that moved on is moot
        board = os.path.join(d, "kanban.db")
        with contextlib.closing(sqlite3.connect(board)) as db:
            db.executescript("CREATE TABLE tasks(id, status); CREATE TABLE task_events(task_id, kind, created_at);"
                             "INSERT INTO tasks VALUES('t_aaaa1111','scheduled'),('t_bbbb2222','running');"
                             "INSERT INTO task_events VALUES('t_aaaa1111','unblocked',100);")
        ask = "admin: unblock t_aaaa1111 - PR merged"
        assert already_resumed(ask, 90, board) and not already_resumed(ask, 110, board)
        assert already_resumed("admin: unblock t_bbbb2222 now", 110, board)
        assert not already_resumed("admin: unblock t_cccc3333", 1, board)
        assert not already_resumed("search broke on t_bbbb2222", 1, board) and not already_resumed(ask, 90, d + "/none")
    # pending: open alerts the assistant hasn't handled since they (re)opened; warnings and known ones never
    rid = s["issues"]["REPORTED|tools|x"]["id"]
    assert any(line.startswith(rid + " | REPORTED | tools | ") for line in pending(s, {}))
    assert not any(line.startswith(rid) for line in pending(s, {rid: {"outcome": "asked", "reopened": 0}}))
    assert not any("| WARNING |" in line or "plugins" in line for line in pending(s, {}))
    s["issues"]["REPORTED|tools|x"]["reopened"] = 1                      # came back after being handled
    assert any(line.startswith(rid) for line in pending(s, {rid: {"outcome": "asked", "reopened": 0}}))
    # a note from before the record was deleted and recreated does not hide the new occurrence
    s["issues"]["REPORTED|tools|x"]["reopened"] = 0
    first = s["issues"]["REPORTED|tools|x"]["first"]
    for old in ({"ts": first - 40 * 86400}, {"at": stamp(time.time() - 40 * 86400)}):
        rec = {"id": rid, "first": time.time() if "at" in old else first}
        assert not covers({"outcome": "transient", "reopened": 0, **old}, rec)
    assert any(line.startswith(rid) for line in pending(s, {rid: {"outcome": "transient", "reopened": 0, "ts": first - 86400}}))
    assert not any(line.startswith(rid) for line in pending(s, {rid: {"outcome": "asked", "reopened": 0, "ts": first + 5}}))
    # escalation: a new alert waits ESCALATE_AFTER; handled or closed ones are never posted, unhandled ones once
    e = {}
    new = ("ERROR|z|bang", "ERROR", "z", "team", "bang", now)
    assert update(e, [new], known, now, False) and escalate(e, {}, now + 60) == []
    assert escalate(e, {}, now + ESCALATE_AFTER + 1) and escalate(e, {}, now + ESCALATE_AFTER + 600) == []
    f = {}
    update(f, [new], known, now, False)
    fid = f["issues"]["ERROR|z|bang"]["id"]
    assert escalate(f, {fid: {"outcome": "transient", "reopened": 0}}, now + ESCALATE_AFTER + 1) == []
    # known-add: anchored, matches, not a job/check/report, not broad
    r = {"level": "ERROR", "source": "tools.checkpoint_manager", "id": "abc123",
         "sample": "Git command skipped: git add -A (working directory not found: /x)"}
    tmp = os.path.join("/tmp", f"known-selftest-{os.getpid()}.txt")
    try:
        assert known_add(r, r"^tools\.checkpoint_manager: Git command skipped: git add -A \(working directory not found: ",
                         "harmless", (tmp,)) == "" and "abc123" in open(tmp).read()
        assert "anchor" in known_add(r, r"Git command skipped", "x", (tmp,))
        assert "broad" in known_add(r, r"^tools\.checkpoint_manager: .*", "x", (tmp,))
        assert "doesn't match" in known_add(r, r"^tools\.checkpoint_manager: something else entirely", "x", (tmp,))
        assert "can't" in known_add({**r, "level": "JOB"}, r"^tools\.checkpoint_manager: Git command skipped", "x", (tmp,))
        assert "broad" in known_add({**r, "source": "agent.tool_executor", "sample": "Tool terminal returned error (1s)"},
                                    r"^agent\.tool_executor: Tool terminal returned", "x", (tmp,))
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    # dated HANDOFF lines become an issue on their date, not before; other lines are ignored
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write("# Open items\n- due 2026-12-01: enable the thing, then delete this line\n"
                "- due 2026-11-15: remove the guard\n- not dated\n  - due 2026-11-01: nested is fine\n")
    try:
        at = time.mktime(time.strptime("2026-11-20 12:00", "%Y-%m-%d %H:%M"))
        ev = list(due_events(at, f.name))
        assert [e[4] for e in ev] == ["due 2026-11-15 (HANDOFF.md): remove the guard",
                                      "due 2026-11-01 (HANDOFF.md): nested is fine"], ev
        assert ev[0][1] == "REPORTED" and ev[0][0].startswith("REPORTED|handoff|2026-11-15|")
        assert list(due_events(at, f.name + ".missing")) == []
    finally:
        os.unlink(f.name)
    print("issue-digest selftest ok")


def locked(fn, *args):
    """Run fn holding the state lock: the digest and `issues` both rewrite state.json from a copy they loaded, so
    without it a resolve made while the digest scans logs is overwritten (lost)."""
    import fcntl
    os.makedirs(DIR, exist_ok=True)
    with open(os.path.join(DIR, ".state.lock"), "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        return fn(*args)


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
        assert locked(lambda x: x + 1, 1) == 2 and os.path.exists(os.path.join(DIR, ".state.lock"))
    elif os.path.basename(sys.argv[0]) == "issues" or sys.argv[1:2] in (["list"], ["resolve"], ["reopen"], ["pending"],
                                                                          ["show"], ["handled"], ["known-add"]):
        locked(cli, sys.argv[1:])
    else:
        locked(main)
