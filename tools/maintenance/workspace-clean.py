#!/usr/bin/env python3
"""Cleanup of agent work folders that nothing else removes, every 6 hours.

Card workspaces (~/.hermes/kanban/workspaces/<card>) hold worktrees, Flutter test environments and evidence copies;
they can fill a disk within days. Long-lived cards also keep a fresh clone or build per QA or test
round (qa-12-app-1828, ci-20261127-2116, ...), and agents leave folders in /tmp and dated worktrees in ~/work.
This removes:
  - the workspace of a card that is done or archived and has had no board event for DONE_DAYS (default 3), and of a
    card that no longer exists;
  - inside any card that is not running: temporary local-CI copies (top-level `ci-*-env-*` and `*.tmp*` directories)
    and Flutter browser-test temp folders (`name.XXXXXX` holding only flutter_tools.* and Chromium temp dirs)
    older than TEMP_HOURS (default 6), and per-run copies (top-level directories whose name carries a date or run
    stamp, four or more digits) untouched for RUN_DAYS (default 2) that are a git checkout or bigger than RUN_MIN_MB
    (default 100), always keeping the card's KEEP_RUNS (default 2) newest. Small dated folders (usually evidence an
    agent may reread), directories with stable names (app, repo, source-repair, ...) and plain files stay;
  - inside a card that is not running and has had no board event for CACHE_DAYS (default 2): the Flutter/Dart build
    output (`build/` and `.dart_tool/` directories, rebuilt by the next build) inside its git checkouts, nested app
    folders too, when git ignores the directory and tracks nothing in it. Nothing else in the checkout is touched;
  - inside any card that is not running: Android emulator disks (`*.avd`) untouched for RUN_DAYS, about 1.5 GB each and
    made anew by the next test (five in three parked cards);
  - in ~/work/tmp/<card>...: emulator disks of a card that is done or archived, untouched for AVD_HOURS (default 24);
  - in /tmp and ~/work/tmp: directories this user owns that nothing touched for TMP_DAYS (default 3) / WORK_TMP_DAYS (default 2), except system, tmux, Claude and
    Hermes folders;
  - in ~/work/<project>/ and ~/work/<project>/*-worktrees/: dated git worktrees (a `.git` file, a date in the name)
    untouched for WORK_DAYS (default 7).
It also stops orphaned bundled headless Chromium trees with a Flutter-generated profile after 24 hours, only while
no test owns them. `--flutter-browsers-only` runs just that pass; add `--dry-run` to preview it without signals.
A running card is never touched, and nothing a live process has as its working directory is removed. Evidence lives
on the card and in GitHub, and Hermes recreates a worktree when a card reopens. Each run also records disk use in
~/.local/state/disk-samples; `--growth` prints one warning line when / grew by more than GROWTH_GB (default 10) in
the last day and three more such days would fill it (the self-check reports it). It then runs `hermes pm gc`, which removes the dependency environments
of old Hermes and plugin versions once nothing has used them for a day, and removes anonymous Docker volumes (64-hex
names) that no container uses and that are older than DOCKER_DAYS (default 2): test stacks leave about 50 a day. It also
removes dated backup copies (`*.bak*`, `*.orig*`, `*.pre-<date>*` files in ~/agents and ~/.hermes/scripts,
not in config-history or backups; ~/.hermes/kanban.db.bak*) older than BAK_DAYS (default 7), coding-run logs in ~/.local/state/claude-runs older
than RUNLOG_DAYS (default 14), and Docker build cache older than 3 days plus dangling images (tagged images stay). It also trims the Dart
analyzer's cache (~/.dartServer/.analysis-driver, rebuilt on demand): entries neither read nor written for DART_DAYS
(default 7). Once a night (the run before 06:00) it deletes local branches of the checkouts in ~/work whose GitHub PR is
merged: only when that PR holds every commit of the branch, no worktree uses it and no open PR has its name. A worktree in
a `*-worktrees/` folder untouched for TREE_DAYS (default 3) goes first when git finds no uncommitted file in it. Each branch is
noted with its commit in ~/.local/state/branches-removed.log (`git branch NAME COMMIT` brings it back: the
checkout is set to never prune old commits, which clones that borrow its objects need too).
Prints one summary line when it freed space; `--dry-run` lists what it
would remove; `--selftest`.
Runs every 6 hours from crontab (`15 */6 * * * python3 ~/agents/src/workspace-clean/workspace-clean.py`).
"""
from contextlib import ExitStack, closing
from pathlib import Path
from typing import NamedTuple
import fcntl
import glob
import json
import os
import re
import select
import shutil
import signal
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time

H = os.path.expanduser("~")
WS = f"{H}/.hermes/kanban/workspaces"
DB = f"{H}/.hermes/kanban.db"
SAMPLES = f"{H}/.local/state/disk-samples"
DONE_DAYS = float(os.environ.get("WORKSPACE_DONE_DAYS", 3))
TEMP_HOURS = float(os.environ.get("WORKSPACE_TEMP_HOURS", 6))
RUN_DAYS = float(os.environ.get("WORKSPACE_RUN_DAYS", 2))
CACHE_DAYS = float(os.environ.get("WORKSPACE_CACHE_DAYS", 2))
CACHES = ("build", ".dart_tool")
KEEP_RUNS = int(os.environ.get("WORKSPACE_KEEP_RUNS", 2))
RUN_MIN_MB = float(os.environ.get("WORKSPACE_RUN_MIN_MB", 100))
TMP_DAYS = float(os.environ.get("WORKSPACE_TMP_DAYS", 3))
WORK_TMP_DAYS = float(os.environ.get("WORKSPACE_WORK_TMP_DAYS", 2))  # ~/work/tmp: agent scratch
AVD_HOURS = float(os.environ.get("WORKSPACE_AVD_HOURS", 24))  # a finished card's emulator disks in ~/work/tmp
WORK_DAYS = float(os.environ.get("WORKSPACE_WORK_DAYS", 7))
TREE_DAYS = float(os.environ.get("WORKSPACE_TREE_DAYS", 3))
GROWTH_GB = float(os.environ.get("WORKSPACE_GROWTH_GB", 10))
DOCKER_DAYS = float(os.environ.get("WORKSPACE_DOCKER_DAYS", 2))
BAK_DAYS = float(os.environ.get("WORKSPACE_BAK_DAYS", 7))
RUNLOG_DAYS = float(os.environ.get("WORKSPACE_RUNLOG_DAYS", 14))
DART_DAYS = float(os.environ.get("WORKSPACE_DART_DAYS", 7))
BAK = re.compile(r"\.(bak|orig)([-._].*)?$|\.pre-[\w.-]*20\d{6}")  # dated copies agents leave beside an edit
TEMP = re.compile(r"^(ci-[\w.-]+|.*\.tmp[\w.-]*|[\w.-]+-\d{8}-\d{4}\.[A-Za-z0-9]{6})$")  # local-CI runs, mktemp dirs
RUN = re.compile(r"\d{4}")  # a date, time or run number in the name marks a per-run copy
DATED = re.compile(r"20\d{6}")
HELPERS = ("adb", "Xvfb")  # background servers whose working directory means nothing
MKTEMP = re.compile(r"^[\w-]+\.[A-Za-z0-9]{6}$")
BROWSER_TMP = re.compile(r"^(flutter_tools\.|\.?org\.chromium\.Chromium\.)[A-Za-z0-9]{6}$")
TMP_KEEP = re.compile(r"^(\.|systemd-|tmux-|snap-|claude|hermes|codex|camofox|pytest-of-|ssh-|pyright|node-compile-cache)")


def size(p):
    total = 0
    for root, _, files in os.walk(p, followlinks=False):
        for f in files:
            try:
                total += os.lstat(os.path.join(root, f)).st_size
            except OSError:
                pass
    return total


def newest(p, depth=2):
    """Latest mtime of p and its entries down to `depth` levels (cheap: copies are rarely edited deep inside)."""
    best = os.lstat(p).st_mtime
    if depth and os.path.isdir(p) and not os.path.islink(p):
        try:
            for e in os.scandir(p):
                try:
                    best = max(best, newest(e.path, depth - 1) if e.is_dir(follow_symlinks=False) else e.stat(follow_symlinks=False).st_mtime)
                except OSError:
                    pass
        except OSError:
            pass
    return best


def bigger_than(p, limit):
    """True once the files under p pass `limit` bytes (stops walking early)."""
    total = 0
    for root, _, files in os.walk(p, followlinks=False):
        for f in files:
            try:
                total += os.lstat(os.path.join(root, f)).st_size
            except OSError:
                pass
            if total > limit:
                return True
    return False


def disposable(q):
    """A git checkout or a big build/test tree; small folders are usually evidence an agent may reread."""
    if os.path.exists(os.path.join(q, ".git")):
        return True
    try:
        if any(e.is_dir(follow_symlinks=False) and os.path.exists(os.path.join(e.path, ".git")) for e in os.scandir(q)):
            return True
    except OSError:
        return False
    return bigger_than(q, RUN_MIN_MB * 2**20)


def live_cwds(proc="/proc"):
    """Working directories of live processes, except HELPERS: they outlive the test that started them, never read their
    start folder, and one adb server kept 7 GB of a finished card."""
    out = set()
    for d in glob.glob(f"{proc}/[0-9]*"):
        try:
            with open(f"{d}/comm") as fh:
                if fh.read().strip() in HELPERS:
                    continue
            out.add(os.readlink(f"{d}/cwd"))
        except OSError:
            pass
    return out


class BrowserProc(NamedTuple):
    ppid: int
    sid: int
    start: int
    args: tuple
    exe: str
    cwd: str


def browser_process(proc, pid):
    p = Path(proc) / str(pid)
    if p.stat().st_uid != os.getuid():
        return None
    fields = (p / "stat").read_text(errors="replace").rpartition(")")[2].split()
    if fields[0] in ("Z", "X"):
        return None
    args = tuple(map(os.fsdecode, (p / "cmdline").read_bytes().rstrip(b"\0").split(b"\0")))

    def link(name):
        try:
            return os.readlink(p / name).removesuffix(" (deleted)")
        except (FileNotFoundError, PermissionError):
            return ""

    exe = link("exe")
    # Bundled Chromium may replace argv with one space-separated process title.
    # Never interpret shell commands or other processes' arbitrary titles as flags.
    if (len(args) == 1 and exe and args[0].startswith(exe + " ")
            and re.search(r"/chromium-[^/]+/chrome-linux64/(chrome|chrome_crashpad_handler)$", exe)):
        args = tuple(args[0].split())
    return BrowserProc(int(fields[1]), int(fields[3]), int(fields[19]), args, exe, link("cwd"))


def flutter_profile(args):
    dirs = [a.split("=", 1)[1] for a in args if a.startswith("--user-data-dir=")]
    if len(dirs) != 1 or not os.path.isabs(dirs[0]) or os.path.normpath(dirs[0]) != dirs[0]:
        return None
    path = Path(dirs[0])
    folder = path.parent if re.fullmatch(r"flutter_tools_chrome_device\.[A-Za-z0-9]{6}", path.name) else path
    return path if re.fullmatch(r"flutter_tools\.[A-Za-z0-9]{6}", folder.name) else None


def running_browser_cards(db, home):
    boards = [Path(db)]
    folder = Path(home) / ".hermes/kanban/boards"
    if folder.is_dir():
        boards.extend(d / "kanban.db" for d in folder.iterdir() if d.name != "default" and d.is_dir()
                      and ((d / "board.json").exists() or (d / "kanban.db").exists()))
    running = set()
    for board in boards:
        with closing(sqlite3.connect(board.as_uri() + "?mode=ro", uri=True, timeout=1)) as conn:
            running.update(conn.execute("SELECT id, assignee FROM tasks WHERE status='running'"))
    return running


def flutter_test_process(proc):
    # A Flutter tool, direct Dart test, or detached/queued test wrapper anywhere on this user is a veto.
    markers = {"flutter", "flutter_tools.snapshot", "flutter_tools.dart", "flutter_tools_aot.dart.snapshot",
               "frontend_server.dart.snapshot", "frontend_server_aot.dart.snapshot", "test.dart", "heavy-slot", "coding-run"}
    args = {os.path.basename(a) for a in proc.args[:5]}
    return bool(args & markers or ("test" in args and os.path.basename(proc.exe) in {"dart", "dartvm", "dartaotruntime"}))


def debugger_attached(proc, args):
    ports = {int(m[1]) for arg in args if (m := re.fullmatch(r"--remote-debugging-port=([0-9]{1,5})", arg))}
    if len(ports) != 1 or not 0 < next(iter(ports)) <= 65535:
        return True  # cannot establish that its debugger is idle
    for name in ("tcp", "tcp6"):
        try:
            with open(f"{proc}/net/{name}") as f:
                next(f, None)  # header
                for row in f:
                    _, local, remote, state, *_ = row.split()
                    if state in {"01", "02", "03"} and any(int(addr.rsplit(":", 1)[1], 16) in ports for addr in (local, remote)):
                        return True
        except FileNotFoundError:
            if name == "tcp":
                raise
    return False


def browser_tree(processes, root, ticks):
    """Use the parent chain, not process names; include an unshared, verified detached Crashpad handler."""
    children = {root}
    while new := {pid for pid, p in processes.items() if p.ppid in children} - children:
        children.update(new)
    handlers = {}
    for pid, p in processes.items():
        for arg in p.args:
            if m := re.fullmatch(r"--crashpad-handler-pid=([0-9]+)", arg):
                handlers.setdefault(int(m[1]), set()).add(pid)
    browser = processes[root]
    for pid, refs in handlers.items():
        p = processes.get(pid)
        if (p and refs <= children and p.ppid == 1 and "--monitor-self" in p.args
                and p.exe == str(Path(browser.exe).with_name("chrome_crashpad_handler"))
                and 0 <= p.start - browser.start <= 5 * ticks):
            children.add(pid)
    return children


def stop_browser_tree(proc, processes, root, tree):
    """Pin process identities with pidfds; never signal a reused PID or a process group."""
    with ExitStack() as stack:
        fds = {}
        for pid in sorted(tree):
            try:
                fd = os.pidfd_open(pid)
                stack.callback(os.close, fd)
                if browser_process(proc, pid) != processes[pid]:
                    return [], []  # snapshot changed: leave the tree until the next pass
                fds[pid] = fd
            except (FileNotFoundError, ProcessLookupError):
                if pid == root:
                    return [], []
        poll = select.poll()
        pending = {}
        for pid in [root, *sorted(tree - {root})]:
            if pid not in fds:
                continue
            fd = fds[pid]
            try:
                signal.pidfd_send_signal(fd, signal.SIGTERM)
            except ProcessLookupError:
                continue
            pending[fd] = pid
            poll.register(fd, select.POLLIN)
        stopped = []
        deadline = time.monotonic() + 3
        while pending and (left := deadline - time.monotonic()) > 0:
            for fd, _ in poll.poll(max(1, int(left * 1000))):
                stopped.append(pending.pop(fd))
                poll.unregister(fd)
        return sorted(stopped), sorted(pending.values())


def reap_flutter_browsers(db, dry=False, home=H, proc="/proc", only=()):
    try:
        ticks = os.sysconf("SC_CLK_TCK")
        uptime = float((Path(proc) / "uptime").read_text().split()[0])
        processes = {}
        for directory in Path(proc).iterdir():
            if directory.name.isdecimal():
                try:
                    pid = int(directory.name)
                    if p := browser_process(proc, pid):
                        processes[pid] = p
                except (FileNotFoundError, ProcessLookupError):
                    continue
        binaries = {str(p.resolve()) for p in Path(home).glob(".hermes/tools/chromium-*/chrome-linux64/chrome")}
        roots = {pid for pid, p in processes.items() if (not only or pid in only) and p.ppid == 1 and p.exe in binaries
                 and uptime - p.start / ticks > 86400 and flutter_profile(p.args)
                 and {"--headless", "--headless=new", "--headless=old"}.intersection(p.args)
                 and not any(a == "--type" or a.startswith("--type=") for a in p.args)
                 and any(a.startswith("--remote-debugging-port=") for a in p.args)}
        if not roots or any(flutter_test_process(p) for p in processes.values()):
            return
        with ExitStack() as stack:
            # Hold shared locks through signaling to prevent heavy-slot starting in the check/stop gap.
            for suffix in ("", ".quick", ".supabase"):
                try:
                    lock = stack.enter_context(open(f"{home}/.local/state/heavy-tests.lock{suffix}", "rb"))
                    fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
                except FileNotFoundError:
                    continue
                except BlockingIOError:
                    return
            coding = Path(home) / ".local/bin/coding-run"
            if coding.exists():
                check = subprocess.run([str(coding), "list"], capture_output=True, text=True, timeout=5)
                if check.returncode or check.stdout.strip() != "no coding runs are running":
                    return
            for pid in sorted(roots):
                p = processes[pid]
                profile = flutter_profile(p.args)
                if not profile.is_relative_to(home) and not profile.is_relative_to("/tmp"):
                    continue
                owner = re.search(r"/\.hermes/profiles/([^/]+)/", str(profile))
                card_ids = {part for path in (profile, Path(p.cwd)) for part in path.parts
                            if re.fullmatch(r"t_[a-f0-9]{8}", part)}
                running = running_browser_cards(db, home)
                if any(card in card_ids or (owner and assignee == owner[1]) for card, assignee in running):
                    continue
                tree = browser_tree(processes, pid, ticks)
                if (any(other.sid == p.sid for key, other in processes.items() if key not in tree)
                        or debugger_attached(proc, p.args)):
                    continue
                if dry:
                    print(f"workspace-clean would stop orphan Flutter Chromium {pid}: PIDs {','.join(map(str, sorted(tree)))}")
                    continue
                stopped, pending = stop_browser_tree(proc, processes, pid, tree)
                stamp = time.strftime("%F %T")
                if stopped:
                    print(f"{stamp} workspace-clean stopped orphan Flutter Chromium {pid}: PIDs {','.join(map(str, stopped))}", flush=True)
                if pending:
                    print(f"{stamp} workspace-clean Flutter Chromium {pid} did not exit after TERM: PIDs {','.join(map(str, pending))}", flush=True)
    except (AttributeError, OSError, ValueError, IndexError, sqlite3.Error, subprocess.SubprocessError) as e:
        print(f"workspace-clean Flutter browser cleanup skipped: {type(e).__name__}", file=sys.stderr)


def browser_temp(q):
    """A mktemp folder (name.XXXXXX) holding nothing but Flutter/Chromium test temp dirs, about 430 MB per browser start."""
    if not MKTEMP.match(os.path.basename(q)):
        return False
    try:
        names = os.listdir(q)
    except OSError:
        return False
    return any(n.startswith("flutter_tools.") for n in names) and all(BROWSER_TMP.match(n) for n in names)


def busy(p, cwds):
    return any(c == p or c.startswith(p + os.sep) for c in cwds)


def checkout(d, top):
    """The git checkout (a `.git` dir or file) holding d, searched up to `top`, or None."""
    while True:
        if os.path.exists(os.path.join(d, ".git")):
            return d
        if d == top or not d.startswith(top + os.sep):
            return None
        d = os.path.dirname(d)


def caches(p, cwds=frozenset()):
    """Build output dirs (CACHES) inside the git checkouts under p that git ignores and tracks nothing in."""
    out = []
    for root, dirs, _ in os.walk(p):
        for e in [x for x in dirs if x in CACHES]:
            dirs.remove(e)
            c, repo = os.path.join(root, e), checkout(root, p)
            if not repo or os.path.islink(c) or busy(repo, cwds):
                continue
            git = ["git", "-C", root]
            if (subprocess.run(git + ["check-ignore", "-q", e + "/"], capture_output=True).returncode == 0
                    and not subprocess.run(git + ["ls-files", "--", e], capture_output=True, text=True).stdout.strip()):
                out.append(c)
        dirs[:] = [x for x in dirs if x not in (".git", "node_modules")]  # package contents are not build output
    return out


def plan(conn, ws, now, cwds=frozenset()):
    """[(path, why)] to remove from the card workspaces."""
    out = []
    for d in sorted(os.listdir(ws)):
        p = os.path.join(ws, d)
        if not os.path.isdir(p) or os.path.islink(p):
            continue
        row = conn.execute("SELECT status FROM tasks WHERE id = ?", (d,)).fetchone()
        if row is None:
            if now - os.path.getmtime(p) > DONE_DAYS * 86400 and not busy(p, cwds):
                out.append((p, "card no longer exists"))
            continue
        status = row[0]
        if status == "running":
            continue
        last = conn.execute("SELECT MAX(created_at) FROM task_events WHERE task_id = ?", (d,)).fetchone()[0] or 0
        if status in ("done", "archived") and now - float(last) > DONE_DAYS * 86400:
            if not busy(p, cwds):
                out.append((p, f"card {status} {int((now - float(last)) / 86400)} days"))
            continue
        runs = []
        for e in os.listdir(p):
            q = os.path.join(p, e)
            if not os.path.isdir(q) or os.path.islink(q) or busy(q, cwds):
                continue
            if TEMP.match(e) or browser_temp(q):
                if now - os.path.getmtime(q) > TEMP_HOURS * 3600:
                    out.append((q, "temporary CI copy"))
            elif RUN.search(e):
                runs.append((newest(q), q))
        runs.sort(reverse=True)
        for when, q in runs[KEEP_RUNS:]:
            if now - when > RUN_DAYS * 86400 and disposable(q):
                out.append((q, f"per-run copy, untouched {int((now - when) / 86400)} days"))
        gone = tuple(q + os.sep for q, _ in out)
        out += [(q, "emulator disk") for n in range(5) for q in glob.glob(f"{p}/{'*/' * n}*.avd") if os.path.isdir(q)
                and not os.path.islink(q) and not q.startswith(gone) and now - newest(q) > RUN_DAYS * 86400]
        if now - float(last) > CACHE_DAYS * 86400:
            gone = tuple(q + os.sep for q, _ in out)
            out += [(c, f"build output, card idle {int((now - float(last)) / 86400)} days")
                    for c in caches(p, cwds) if not c.startswith(gone)]
    return out


def plan_tmp(tmp, now, uid, cwds=frozenset(), days=None):
    days = TMP_DAYS if days is None else days
    out = []
    for e in sorted(os.listdir(tmp)):
        q = os.path.join(tmp, e)
        try:
            st = os.lstat(q)
        except OSError:
            continue
        if TMP_KEEP.match(e) or st.st_uid != uid or not os.path.isdir(q) or os.path.islink(q) or busy(q, cwds):
            continue
        when = newest(q, 3)
        if now - when > days * 86400:
            out.append((q, f"{tmp.replace(H, '~')} folder untouched {int((now - when) / 86400)} days"))
    return out


def plan_done_avds(conn, tmp, now, cwds=frozenset()):
    """Emulator disks (about 2 GB each) of finished cards. A running emulator writes to its disk, so it is never old."""
    out = []
    for d in sorted(glob.glob(f"{tmp}/t_*")):
        m = re.match(r"t_[0-9a-f]{8}(?![0-9a-f])", os.path.basename(d))
        row = m and conn.execute("SELECT status FROM tasks WHERE id = ?", (m[0],)).fetchone()
        if not row or row[0] not in ("done", "archived") or os.path.islink(d):
            continue
        out += [(q, "emulator disk of a finished card") for n in range(5) for q in glob.glob(f"{d}/{'*/' * n}*.avd")
                if os.path.isdir(q) and not os.path.islink(q) and not busy(q, cwds) and now - newest(q) > AVD_HOURS * 3600]
    return out


def plan_work(work, now, cwds=frozenset()):
    out = []
    for q in sorted(glob.glob(f"{work}/*/*") + glob.glob(f"{work}/*/*-worktrees/*")):
        e = os.path.basename(q)
        if not DATED.search(e) or not os.path.isfile(os.path.join(q, ".git")) or os.path.islink(q) or busy(q, cwds):
            continue
        when = newest(q)
        if now - when > WORK_DAYS * 86400:
            out.append((q, f"dated worktree untouched {int((now - when) / 86400)} days"))
    return out


def used_bytes(path="/"):
    st = os.statvfs(path)
    return (st.f_blocks - st.f_bfree) * st.f_frsize


def record_sample(now, used, path=SAMPLES):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = open(path).read().splitlines()[-59:] if os.path.exists(path) else []
    with open(path, "w") as fh:
        fh.write("\n".join(lines + [f"{int(now)} {used}"]) + "\n")


def growth(now, used, free, path=SAMPLES):
    """A warning when / grew by more than GROWTH_GB since the newest sample at least 20 h old and three more such days
    would fill it, else ''. Busy days that the cleanup undoes are not worth a warning."""
    try:
        rows = [tuple(map(int, l.split())) for l in open(path) if l.strip()]
    except (OSError, ValueError):
        return ""
    old = [r for r in rows if now - r[0] >= 20 * 3600]
    if not old:
        return ""
    t, u = old[-1]
    gb = (used - u) / 1e9
    if gb > GROWTH_GB and free / 1e9 < 3 * gb:
        return (f"disk / grew {gb:.0f} GB in {(now - t) / 3600:.0f} h and has {free / 1e9:.0f} GB free: find the source with "
                f"du -xh --max-depth=2 ~ | sort -rh | head; workspace-clean --dry-run shows what the cleanup would remove")
    return ""


def docker_volumes(now, dry=False):
    """Anonymous Docker volumes no container uses, older than DOCKER_DAYS. Named volumes (a Supabase stack's data) stay."""
    if not shutil.which("docker"):
        return 0
    try:
        names = subprocess.run(["docker", "volume", "ls", "-q", "-f", "dangling=true"], capture_output=True, text=True,
                               timeout=60).stdout.split()
        names = [n for n in names if re.fullmatch(r"[0-9a-f]{64}", n)]
        if not names:
            return 0
        out = subprocess.run(["docker", "volume", "inspect", "-f", "{{.Name}} {{.CreatedAt}}", *names],
                             capture_output=True, text=True, timeout=120).stdout.splitlines()
    except (OSError, subprocess.TimeoutExpired):
        return 0
    old = []
    for line in out:
        name, _, created = line.partition(" ")
        try:
            t = time.mktime(time.strptime(created[:19], "%Y-%m-%dT%H:%M:%S"))
        except ValueError:
            continue
        if now - t > DOCKER_DAYS * 86400:
            old.append(name)
    if dry:
        if old:
            print(f"would remove {len(old)} unused anonymous Docker volumes")
        return 0
    removed = 0
    for i in range(0, len(old), 50):
        r = subprocess.run(["docker", "volume", "rm", *old[i:i + 50]], capture_output=True, text=True, timeout=300)
        removed += len(r.stdout.split())
    return removed


def _changed(p):
    """When a file last changed or was put here: `cp -p` and `mv` keep the original's old mtime on a fresh backup."""
    st = os.stat(p)
    return max(st.st_mtime, st.st_ctime)


def plan_files(now, home=H):
    """Old dated backup copies and coding-run logs: (path, why) for plain files only."""
    out = []
    for top in (f"{home}/agents", f"{home}/.hermes/scripts"):
        for root, dirs, files in os.walk(top):
            dirs[:] = [d for d in dirs if d not in ("config-history", "backups", ".git", "src")] if root == top else \
                      ([] if root.count(os.sep) - top.count(os.sep) >= 2 else [d for d in dirs if d != ".git"])
            for f in files:
                p = os.path.join(root, f)
                if BAK.search(f) and os.path.isfile(p) and not os.path.islink(p) and now - _changed(p) > BAK_DAYS * 86400:
                    out.append((p, f"backup copy older than {BAK_DAYS:g} days"))
    for p in glob.glob(f"{home}/.hermes/kanban.db.bak*"):  # copies made before a board repair, up to 70 MB each
        if os.path.isfile(p) and not os.path.islink(p) and now - _changed(p) > BAK_DAYS * 86400:
            out.append((p, f"board copy older than {BAK_DAYS:g} days"))
    runs = f"{home}/.local/state/claude-runs"
    for p in glob.glob(f"{runs}/*"):
        if os.path.isfile(p) and now - os.path.getmtime(p) > RUNLOG_DAYS * 86400:
            out.append((p, f"coding-run log older than {RUNLOG_DAYS:g} days"))
    return out


def plan_dart(now, home=H):
    """[(path, bytes)] of Dart analyzer cache entries nothing read or wrote for DART_DAYS (5 GB in four weeks)."""
    out = []
    for root, _, files in os.walk(f"{home}/.dartServer/.analysis-driver"):
        for f in files:
            p = os.path.join(root, f)
            try:
                st = os.lstat(p)
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode) and now - max(st.st_mtime, st.st_atime) > DART_DAYS * 86400:
                out.append((p, st.st_size))
    return out


def _git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=120)


def merged_prs(repo):
    """(merged {branch: [head commits]}, names with an open PR) from GitHub, or None when it can't be read."""
    gh = shutil.which("gh", path=f"{H}/.local/bin:/usr/local/bin:/usr/bin")
    merged, opened = {}, set()
    for state, limit in (("open", 500), ("merged", 5000)):
        try:
            r = subprocess.run([gh or "gh", "pr", "list", "--state", state, "--limit", str(limit), "--json",
                                "headRefName,headRefOid,isCrossRepository"], cwd=repo, capture_output=True, text=True, timeout=300)
            prs = json.loads(r.stdout) if r.returncode == 0 else None
        except (OSError, ValueError, subprocess.TimeoutExpired):
            prs = None
        if prs is None:
            return None
        for pr in prs:
            if state == "open":
                opened.add(pr["headRefName"])
            elif not pr["isCrossRepository"]:
                merged.setdefault(pr["headRefName"], []).append(pr["headRefOid"])
    return merged, opened


def idle_tree(tree):
    """A worktree in a *-worktrees/ folder that nothing touched for TREE_DAYS and no process works in."""
    return bool(re.search(r"-worktrees/[^/]+$", tree) and os.path.isdir(tree) and not busy(tree, live_cwds())
                and time.time() - newest(tree) > TREE_DAYS * 86400)


def plan_branches(repo, prs=merged_prs):
    """[(branch, commit, worktree or "")] of local branches with nothing left to keep: a merged PR of that name holds all
    their commits."""
    refs = _git(repo, "for-each-ref", "refs/heads", "--format=%(refname:short)%09%(objectname)%09%(worktreepath)").stdout
    main = _git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD").stdout.strip().partition("/")[2]
    free = [(n, c, tree) for n, c, tree in (l.split("\t") for l in refs.splitlines())
            if n not in ("main", "master", main) and (not tree or idle_tree(tree))]
    found = prs(repo) if free else None
    if not found:
        return []
    merged, opened = found
    return [(n, c, tree) for n, c, tree in free if n not in opened and any(
        c == head or _git(repo, "merge-base", "--is-ancestor", c, head).returncode == 0 for head in merged.get(n, []))]


def clean_branches(repo, log, dry=False, prs=merged_prs):
    done, found = 0, plan_branches(repo, prs)
    # shared clones (.git/objects/info/alternates) read this checkout's objects: gc must not drop the branches' commits
    if found and not dry and _git(repo, "config", "gc.pruneExpire", "never").returncode:
        return 0
    for name, commit, tree in found:
        if dry:
            print(f"would delete branch {name} ({commit[:9]}) in {repo.replace(H, '~')}" + (f" and its worktree {tree.replace(H, '~')}" if tree else ""))
            continue
        if tree and _git(repo, "worktree", "remove", tree).returncode:   # no --force: git keeps one with uncommitted files
            continue
        with open(log, "a") as f:   # first, so a deleted branch always has its commit on record
            f.write(f"{time.strftime('%F %T')}\t{repo}\t{name}\t{commit}\n")
        done += _git(repo, "branch", "-D", "--", name).returncode == 0
    return done


def docker_cache(dry=False):
    """Docker build cache older than 3 days and dangling images; tagged images (a local stack's) stay."""
    if dry or not shutil.which("docker"):
        return ""
    freed = []
    for cmd in (["docker", "builder", "prune", "-f", "--filter", "until=72h"], ["docker", "image", "prune", "-f"]):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=600).stdout
        except (OSError, subprocess.TimeoutExpired):
            continue
        m = re.search(r"Total(?: reclaimed space)?:\s*([\d.]+\s*[kMGT]?B)", r)
        if m and not m.group(1).startswith("0"):
            freed.append(m.group(1))
    return " + ".join(freed)


def selftest():
    d = tempfile.mkdtemp()
    try:
        ws = os.path.join(d, "ws"); os.makedirs(ws)
        conn = sqlite3.connect(":memory:")
        conn.execute("create table tasks(id text, status text)")
        conn.execute("create table task_events(task_id text, created_at real)")
        now = time.time()
        old = now - 4 * 86400

        def mk(*parts, age=None):
            q = os.path.join(*parts); os.makedirs(q, exist_ok=True)
            if age is not None:
                os.utime(q, (age, age))
            return q
        for tid, st, age in (("t_done", "done", 10), ("t_new", "done", 1), ("t_run", "running", 30), ("t_rdy", "ready", 30)):
            conn.execute("insert into tasks values(?,?)", (tid, st))
            conn.execute("insert into task_events values(?,?)", (tid, now - age * 86400))
            mk(ws, tid, "ci-flutter-env-1.abc", age=now - 2 * 86400)
            mk(ws, tid, "app", age=old)
        # t_rdy: three old per-run copies (the two newest stay), one fresh one, one busy one
        for name, age in (("qa-r1-20261119-0144", old - 300), ("qa-r2-20261120-0100", old - 200),
                          ("qa-r3-20261121-0100", old - 100), ("qa-12-app-1828", now),
                          ("ac1-notes-out-20261114-1528", old - 500)):  # small evidence folder: stays
            q = mk(ws, "t_rdy", name)
            if not name.startswith("ac1"):
                open(os.path.join(q, ".git"), "w").write("gitdir: x\n")
                os.utime(os.path.join(q, ".git"), (age, age))
            os.utime(q, (age, age))
        busy_dir = mk(ws, "t_rdy", "qa-r0-20261118-0100", age=old - 400)
        got = {(os.path.relpath(p, ws), w.split()[0]) for p, w in plan(conn, ws, now, {busy_dir + "/sub"})}
        assert got == {("t_done", "card"), ("t_new/ci-flutter-env-1.abc", "temporary"),
                       ("t_rdy/ci-flutter-env-1.abc", "temporary"), ("t_rdy/qa-r1-20261119-0144", "per-run"),
                       ("t_rdy/qa-r2-20261120-0100", "per-run")}, got
        # Flutter browser temp folders go when old; fresh ones and ones holding anything else stay
        ws3 = mk(d, "ws3")
        conn.execute("insert into tasks values('t_br','scheduled')"); conn.execute("insert into task_events values('t_br',?)", (now,))
        for name, extra, age in (("chrome.wRu2BP", None, old), ("c.74fynq", None, now), ("host.BAZ6ch", "report.json", old)):
            mk(ws3, "t_br", name, "flutter_tools.QUGDOY"); mk(ws3, "t_br", name, "org.chromium.Chromium.RO8H7k")
            if extra:
                open(os.path.join(ws3, "t_br", name, extra), "w").close()
            mk(ws3, "t_br", name, age=age)
        assert [os.path.relpath(p, ws3) for p, _ in plan(conn, ws3, now)] == ["t_br/chrome.wRu2BP"]
        # a stray adb server does not hold its start folder, any other process does
        for pid, comm in (("1", "adb"), ("2", "python3")):
            open(os.path.join(mk(d, "proc", pid), "comm"), "w").write(comm + "\n")
            os.symlink(f"/held/{comm}", os.path.join(d, "proc", pid, "cwd"))
        assert live_cwds(os.path.join(d, "proc")) == {"/held/python3"}
        # build output: only ignored, untracked build/ and .dart_tool/ in checkouts of idle cards nothing runs in
        ws2 = mk(d, "ws2")
        for tid, age in (("t_idle", 3), ("t_fresh", 1), ("t_busy", 3)):
            conn.execute("insert into tasks values(?,?)", (tid, "ready"))
            conn.execute("insert into task_events values(?,?)", (tid, now - age * 86400))
            r = mk(ws2, tid, "repo")
            subprocess.run(["git", "init", "-q", r], check=True)
            open(os.path.join(r, ".gitignore"), "w").write("build/\n.dart_tool/\n")
            for sub in ("build/x", ".dart_tool/y", "apps/app2/build/z", "lib/build/keep.dart", "node_modules/pkg/build/k"):
                os.makedirs(os.path.dirname(os.path.join(r, sub)), exist_ok=True)
                open(os.path.join(r, sub), "w").write("x")
            subprocess.run(["git", "-C", r, "add", "-f", "lib/build/keep.dart"], check=True)  # tracked source: stays
            mk(ws2, tid, "notes", "build")                                                      # not a checkout: stays
        got = sorted(os.path.relpath(p, ws2) for p, _ in plan(conn, ws2, now, {os.path.join(ws2, "t_busy", "repo", "lib")}))
        assert got == ["t_idle/repo/.dart_tool", "t_idle/repo/apps/app2/build", "t_idle/repo/build"], got
        tmp = mk(d, "tmp")
        mk(tmp, "proj-12", age=old); mk(tmp, "fresh-work"); mk(tmp, "claude-1000", age=old); mk(tmp, "systemd-private-x", age=old)
        assert [os.path.basename(p) for p, _ in plan_tmp(tmp, now, os.getuid())] == ["proj-12"]
        assert plan_tmp(tmp, now, os.getuid(), days=10 ** 6) == []  # a long window keeps everything
        for tid, status in (("t_aaaaaaaa", "done"), ("t_bbbbbbbb", "scheduled"), ("t_cccccccc", "done")):
            conn.execute("insert into tasks values(?,?)", (tid, status))
            mk(tmp, tid + "-android", "phone", "avd", "x.avd", age=now - (1 if tid == "t_cccccccc" else 30) * 3600)
        assert [os.path.relpath(p, tmp) for p, _ in plan_done_avds(conn, tmp, now)] == ["t_aaaaaaaa-android/phone/avd/x.avd"]
        assert plan_done_avds(conn, tmp, now, {os.path.join(tmp, "t_aaaaaaaa-android/phone/avd/x.avd")}) == []
        work = mk(d, "work")
        for name, age in (("wt-try-20261109", old - 7 * 86400), ("docs", old - 7 * 86400), ("ci-try-20261124-2342", now)):
            q = mk(work, "proj", name)
            if name != "docs":
                open(os.path.join(q, ".git"), "w").write("gitdir: x\n")
            for x in (q, os.path.join(q, ".git")) if name != "docs" else (q,):
                os.utime(x, (age, age))
        q = mk(work, "proj", "app-worktrees", "issue-20261101-a"); open(os.path.join(q, ".git"), "w").write("gitdir: x\n")
        for x in (q, os.path.join(q, ".git")):
            os.utime(x, (old - 7 * 86400, old - 7 * 86400))
        assert sorted(os.path.basename(p) for p, _ in plan_work(work, now)) == ["issue-20261101-a", "wt-try-20261109"]
        s = os.path.join(d, "samples")
        record_sample(now - 25 * 3600, 100 * 10**9, s); record_sample(now - 2 * 3600, 105 * 10**9, s)
        G = 10**9
        assert growth(now, 108 * G, 5 * G, s) == "" and growth(now, 115 * G, 50 * G, s) == ""
        assert growth(now, 115 * G, 40 * G, s).startswith("disk / grew 15 GB in 25 h and has 40 GB free")
        print("selftest ok")
    finally:
        shutil.rmtree(d)


def selftest_files():
    global _changed
    real, _changed = _changed, os.path.getmtime   # a test file can't be given an old ctime
    d = tempfile.mkdtemp(); now = time.time(); old = now - 30 * 86400
    os.makedirs(f"{d}/agents/issues"); os.makedirs(f"{d}/agents/config-history"); os.makedirs(f"{d}/.local/state/claude-runs")
    os.makedirs(f"{d}/.hermes")
    for rel, t in [(".hermes/kanban.db.bak-2026-12-01", old), (".hermes/kanban.db.bak-2026-12-19", now), (".hermes/kanban.db", old),
                   ("agents/HANDOFF.md.bak-2026-12-01", old), ("agents/HANDOFF.md", old), ("agents/issues/state.json.bak-2026-12-01", old),
                   ("agents/issues/state.json.bak-2026-12-19", now), ("agents/config-history/x.bak-2026-12-01", old),
                   ("agents/notes.pre-edit-20261201", old), (".local/state/claude-runs/a.status", old), (".local/state/claude-runs/b.status", now)]:
        open(f"{d}/{rel}", "w").close(); os.utime(f"{d}/{rel}", (t, t))
    got = sorted(os.path.relpath(p, d) for p, _ in plan_files(now, d))
    assert got == [".hermes/kanban.db.bak-2026-12-01", ".local/state/claude-runs/a.status", "agents/HANDOFF.md.bak-2026-12-01", "agents/issues/state.json.bak-2026-12-01",
                   "agents/notes.pre-edit-20261201"], got
    _changed = real
    assert [os.path.relpath(p, d) for p, _ in plan_files(now, d)] == [".local/state/claude-runs/a.status"], "a fresh backup of an old file stays"
    # Dart cache: only entries both unread and unwritten for a week go; other ~/.dartServer files stay
    assert plan_dart(now, d) == []
    c = f"{d}/.dartServer/.analysis-driver"; os.makedirs(f"{c}/ab")
    for p, a, m in ((f"{c}/old", old, old), (f"{c}/ab/old2", old, old), (f"{c}/read", now, old), (f"{c}/new", now, now), (f"{d}/.dartServer/other", old, old)):
        open(p, "w").close(); os.utime(p, (a, m))
    assert sorted(os.path.basename(p) for p, _ in plan_dart(now, d)) == ["old", "old2"]
    shutil.rmtree(d)


def selftest_branches():
    with tempfile.TemporaryDirectory() as d:
        r, log = f"{d}/repo", f"{d}/log"
        ids = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run(["git", "init", "-q", "-b", "main", r], check=True)
        commit = lambda: (_git(r, *ids, "commit", "-q", "--allow-empty", "-m", "x"), _git(r, "rev-parse", "HEAD").stdout.strip())[1]
        base = commit()
        _git(r, "checkout", "-q", "-b", "done")
        head = commit()
        for name, at in (("behind", base), ("open", head), ("unknown", head), ("used", head), ("extra", head)):
            _git(r, "branch", name, at)
        _git(r, "checkout", "-q", "extra")
        commit()                                                  # a commit its PR never had
        _git(r, "checkout", "-q", "main")
        _git(r, "worktree", "add", "-q", f"{d}/tree", "used")
        prs = lambda repo: ({n: [head] for n in ("done", "behind", "open", "used", "extra", "main")}, {"open"})
        assert sorted(plan_branches(r, prs)) == [("behind", base, ""), ("done", head, "")], plan_branches(r, prs)
        assert plan_branches(r, lambda repo: None) == []          # GitHub unreadable: delete nothing
        assert clean_branches(r, log, prs=prs) == 2 and head in open(log).read()
        left = _git(r, "for-each-ref", "refs/heads", "--format=%(refname:short)").stdout.split()
        assert _git(r, "config", "gc.pruneExpire").stdout.strip() == "never"
        assert left == ["extra", "main", "open", "unknown", "used"], left
        trees = [f"{d}/r-worktrees/{n}" for n in ("idle", "edited", "fresh")]
        for t in trees:
            _git(r, "worktree", "add", "-q", "-b", os.path.basename(t), t, head)
        open(f"{trees[1]}/note", "w").close()                     # not committed: git refuses to remove it
        for t in trees[:2]:
            for f in [t] + glob.glob(f"{t}/*") + [f"{t}/.git"]:
                os.utime(f, (1, 1))
        assert clean_branches(r, log, prs=lambda repo: ({n: [head] for n in ("idle", "edited", "fresh")}, set())) == 1
        assert [os.path.isdir(t) for t in trees] == [False, True, True]


def selftest_flutter_browsers():
    import contextlib
    import io

    with tempfile.TemporaryDirectory() as home:
        proc = f"{home}/proc"
        os.mkdir(proc)
        os.mkdir(f"{proc}/net")
        tcp = Path(proc) / "net/tcp"
        tcp.write_text("header\n")
        with open(f"{proc}/uptime", "w") as f:
            f.write("200000.00 0.00\n")
        chrome = f"{home}/.hermes/tools/chromium-1234/chrome-linux64/chrome"
        os.makedirs(os.path.dirname(chrome))
        open(chrome, "w").close()
        db = f"{home}/.hermes/kanban.db"
        with sqlite3.connect(db) as conn:
            conn.execute("CREATE TABLE tasks(id TEXT, status TEXT, assignee TEXT)")
        cwd = f"{home}/.hermes/kanban/workspaces/t_12345678/app (deleted)"
        data = f"{home}/.hermes/profiles/app-dev/cache/scratch/flutter_tools.ABCDEF/flutter_tools_chrome_device.UVWXYZ"
        ticks = os.sysconf("SC_CLK_TCK")

        def process(pid, *args, ppid=1, age=86401, exe=chrome, workdir=cwd, sid=42, flat=False):
            p = f"{proc}/{pid}"
            os.mkdir(p)
            with open(f"{p}/stat", "w") as f:
                f.write(f"{pid} (a name with ) spaces) S {ppid} 42 {sid}" + " 0" * 15 + f" {(200000-age)*ticks}\n")
            with open(f"{p}/cmdline", "wb") as f:
                f.write((b" " if flat else b"\0").join(os.fsencode(arg) for arg in (exe, *args)) + b"\0")
            os.symlink(exe, f"{p}/exe")
            os.symlink(workdir, f"{p}/cwd")

        def preview():
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                reap_flutter_browsers(db, dry=True, home=home, proc=proc)
            return out.getvalue()

        # Eligible root and its child; other browsers share the same executable.
        launch = (f"--user-data-dir={data}", "--headless=new", "--remote-debugging-port=12345")
        process(101, *launch, flat=True)
        process(102, *launch, "--type=renderer", "--crashpad-handler-pid=109", ppid=101, age=3, flat=True)
        process(109, "--monitor-self", exe=str(Path(chrome).with_name("chrome_crashpad_handler")), sid=49, flat=True)
        process(103, *launch, age=86400, sid=43)
        process(104, *launch, ppid=7, sid=44)
        process(105, f"--user-data-dir={data}", "--remote-debugging-port=12345", sid=45)
        process(106, "--headless", "--remote-debugging-port=12345", f"--user-data-dir={home}/.hermes/browser-profile", sid=46)
        process(107, *launch, exe="/bin/false", sid=47)
        process(108, *launch, "--type=renderer", sid=48)
        assert "PIDs 101,102,109" in preview(), "workspace-clean did not select the stale orphan tree and its handler"
        assert preview().count("would stop") == 1, "another browser was selected"
        tcp.write_text("header\n 0: 0100007F:3039 0100007F:AAAB 01\n")
        assert "would stop" not in preview(), "a browser with an attached debugger was selected"
        tcp.write_text("header\n")
        # A board claim, a managed slot, or an independent Flutter test all veto cleanup.
        with sqlite3.connect(db) as conn:
            conn.execute("INSERT INTO tasks VALUES ('t_12345678', 'running', 'app-dev')")
        assert "would stop" not in preview()
        with sqlite3.connect(db) as conn:
            conn.execute("DELETE FROM tasks")
        state = f"{home}/.local/state"
        os.makedirs(state)
        for suffix in ("", ".quick", ".supabase"):
            with open(f"{state}/heavy-tests.lock{suffix}", "w") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                assert "would stop" not in preview()
        coding = Path(home) / ".local/bin/coding-run"
        coding.parent.mkdir()
        coding.write_text("#!/bin/sh\nprintf '%s\\n' 'fixture RUNNING'\n")
        coding.chmod(0o700)
        assert "would stop" not in preview(), "a live coding run did not veto cleanup"
        coding.unlink()
        process(201, "/opt/flutter/flutter_tools.snapshot", "test", exe="/opt/flutter/dart", sid=99)
        assert "would stop" not in preview()
        shutil.rmtree(f"{proc}/201")
        process(202, "worker", exe="/usr/bin/python3", sid=42)
        assert "would stop" not in preview()


def free_bytes():
    st = os.statvfs(WS)
    return st.f_bavail * st.f_frsize


def main():
    if "--growth" in sys.argv:
        msg = growth(time.time(), used_bytes(), shutil.disk_usage("/").free)
        if msg:
            print(msg)
        return
    if "--flutter-browsers-only" in sys.argv:
        targets = tuple(int(arg) for arg in sys.argv[1:] if arg.isdecimal())
        if any(arg not in ("--dry-run", "--flutter-browsers-only") and not arg.isdecimal() for arg in sys.argv[1:]):
            raise SystemExit("usage: workspace-clean.py --flutter-browsers-only [--dry-run] [PID ...]")
        reap_flutter_browsers(DB, "--dry-run" in sys.argv, only=targets)
        return
    if not os.path.isdir(WS) or not os.path.exists(DB):
        return
    # Deleting tens of GB at full speed stalled the gateway's event loop for >10 s and it lost its running workers
    #: run at idle I/O and CPU priority, one folder at a time with a pause between, and don't walk sizes.
    try:
        os.nice(19)
        subprocess.run(["ionice", "-c3", "-p", str(os.getpid())], capture_output=True)
    except OSError:
        pass
    reap_flutter_browsers(DB, "--dry-run" in sys.argv)
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    now, cwds = time.time(), live_cwds()
    work_tmp = plan_tmp(f"{H}/work/tmp", now, os.getuid(), cwds, WORK_TMP_DAYS) if os.path.isdir(f"{H}/work/tmp") else []
    gone = tuple(p + os.sep for p, _ in work_tmp)
    work_tmp += [x for x in plan_done_avds(conn, f"{H}/work/tmp", now, cwds) if not x[0].startswith(gone)]
    items = plan(conn, WS, now, cwds) + plan_tmp("/tmp", now, os.getuid(), cwds) + work_tmp + plan_work(f"{H}/work", now, cwds)
    files = plan_files(now)
    before, removed = free_bytes(), 0
    for p, why in items:
        if "--dry-run" in sys.argv:
            print(f"would remove {p.replace(H, '~')} ({why}, {size(p) / 1e9:.1f} GB)")
            continue
        subprocess.run(["chmod", "-R", "u+rwX", p], capture_output=True)  # tests leave 0700/0500 folders
        shutil.rmtree(p, ignore_errors=True)
        removed += not os.path.exists(p)
        time.sleep(2)
    nf = 0
    for p, why in files:
        if "--dry-run" in sys.argv:
            print(f"would remove {p.replace(H, '~')} ({why})")
            continue
        try:
            os.remove(p); nf += 1
        except OSError:
            pass
    if nf:
        print(f"{time.strftime('%F %T')} workspace-clean removed {nf} old backup copies and coding-run logs")
    dart = plan_dart(now)
    if dart and "--dry-run" in sys.argv:
        print(f"would remove {len(dart)} Dart analyzer cache entries unused {DART_DAYS:g} days ({sum(b for _, b in dart) / 1e9:.1f} GB)")
    elif dart:
        nd = 0
        for i, (p, _) in enumerate(dart, 1):
            try:
                os.remove(p); nd += 1
            except OSError:
                pass
            if i % 2000 == 0:
                time.sleep(0.5)  # small batches, so the disk stays responsive
        print(f"{time.strftime('%F %T')} workspace-clean removed {nd} unused Dart analyzer cache entries")
    freed = free_bytes() - before
    if removed:  # removed worktrees leave stale entries in their main checkouts
        for git in glob.glob(f"{H}/work/*/.git") + glob.glob(f"{H}/work/*/*/.git"):
            subprocess.run(["git", "-C", os.path.dirname(git), "worktree", "prune"], capture_output=True)
        print(f"{time.strftime('%F %T')} workspace-clean freed {max(freed, 0) / 1e9:.1f} GB ({removed} folders)")
    dry, branches = "--dry-run" in sys.argv, 0
    if dry or time.localtime(now).tm_hour < 6:
        for git in sorted(glob.glob(f"{H}/work/*/.git") + glob.glob(f"{H}/work/*/*/.git")):
            repo = os.path.dirname(git)
            if os.path.isdir(git) and "github.com" in _git(repo, "remote", "get-url", "origin").stdout:
                branches += clean_branches(repo, f"{H}/.local/state/branches-removed.log", dry)
    if branches:
        print(f"{time.strftime('%F %T')} workspace-clean deleted {branches} local branches whose PR is merged")
    if dry:
        docker_volumes(time.time(), dry=True)
    if "--dry-run" not in sys.argv:
        # Each Hermes or plugin update leaves its old dependency environments (tens of GB); Hermes's
        # own gc removes generations nothing has used for a day.
        try:
            gc = subprocess.run([f"{H}/.local/bin/hermes", "pm", "gc"], capture_output=True, text=True, timeout=1800)
            if re.search(r"removed [1-9]\d* dependency generations", gc.stdout):
                print(f"{time.strftime('%F %T')} {gc.stdout.strip().splitlines()[-1]}")
        except (OSError, subprocess.TimeoutExpired):
            pass
        dc = docker_cache()
        if dc:
            print(f"{time.strftime('%F %T')} workspace-clean freed Docker build cache / dangling images: {dc}")
        n = docker_volumes(time.time())
        if n:
            print(f"{time.strftime('%F %T')} workspace-clean removed {n} unused anonymous Docker volumes")
        record_sample(time.time(), used_bytes())


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        selftest_files()
        selftest_branches()
        selftest_flutter_browsers()
        print("files and Flutter browser selftests ok")
    else:
        main()
