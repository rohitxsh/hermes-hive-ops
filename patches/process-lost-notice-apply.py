#!/usr/bin/python3
"""Local Hermes patch (2026-12-10): a background process that dies while the gateway is down (a VM reboot, an OOM kill)
is dropped silently at the next startup. A session that started it with notify_on_complete never hears back, so the
agent waits forever. On 9 Dec a Claude Code fix run was killed by a reboot and its Discord thread stayed idle
for 41 hours. This makes startup recovery queue Hermes's own "lost" completion notice for such a process, so the
session wakes, checks the run's output and reruns it if needed. Entries kept for a later retry (unreaped systemd scope)
are not announced, so each lost process is reported once.

  process-lost-notice-apply.py [--check | --test]   Idempotent; re-run after `hermes update`."""
import shutil
import sys
from pathlib import Path

ROOT = Path.home() / ".hermes/hermes-agent"
F = ROOT / "terminal_backends/process_registry_checkpoint.py"
TAG = ".bak-2026-12-10-process-lost"
MARK = "local patch (2026-12-10): announce processes lost while the gateway was down"
OLD = ('                    unresolved_scope_entries.append(entry)\n'
       '                continue\n'
       '            fields = {f: entry.get(f, _CHECKPOINT_DEFAULTS[f]) for f in _CHECKPOINT_FIELDS}\n')
NEW = ('                    unresolved_scope_entries.append(entry)\n'
       '                    continue\n'
       f'                # {MARK}\n'
       '                if entry.get("notify_on_complete") and entry.get("session_key"):\n'
       '                    try:\n'
       '                        self.completion_queue.put({\n'
       '                            "type": "completion", "session_id": entry.get("session_id", ""),\n'
       '                            "session_key": entry.get("session_key", ""), "task_id": entry.get("task_id", ""),\n'
       '                            "owner_task_id": entry.get("owner_task_id", "") or entry.get("task_id", ""),\n'
       '                            **({"sandbox_key": entry["sandbox_key"]} if entry.get("sandbox_key") else {}),\n'
       '                            "command": entry.get("command", "unknown"), "exit_code": None,\n'
       '                            "completion_reason": "lost", "termination_source": "host restart",\n'
       '                            "output": ("The process was no longer running when the gateway restarted (for example after a "\n'
       '                                       "VM reboot), so its result is unknown. Check its output or log files, then rerun "\n'
       '                                       "it if the work did not finish."),\n'
       '                            "started_at": entry.get("started_at"),\n'
       '                        })\n'
       '                        logger.info("Announced lost background process %s to %s", entry.get("session_id", "?"),\n'
       '                                    entry.get("session_key", "?"))\n'
       '                    except Exception as exc:  # never let the notice break recovery\n'
       '                        logger.warning("Could not announce lost process %s: %s", entry.get("session_id", "?"), exc)\n'
       '                continue\n'
       '            fields = {f: entry.get(f, _CHECKPOINT_DEFAULTS[f]) for f in _CHECKPOINT_FIELDS}\n')


def main(check):
    s = F.read_text()
    if MARK in s:
        print(f"ok (already patched): {F.name}")
        return 0
    if s.count(OLD) != 1:
        print(f"FAIL: {F.name}: anchor not found once (Hermes changed?); patch not applied", file=sys.stderr)
        return 1
    if check:
        print(f"needs patch: {F.name}")
        return 1
    bak = F.with_name(F.name + TAG)
    if not bak.exists():
        shutil.copy2(F, bak)
    F.write_text(s.replace(OLD, NEW))
    compile(F.read_text(), str(F), "exec")
    print(f"patched: {F.name}")
    return 0


def selftest():
    """Recover a checkpoint holding one dead process with notify_on_complete: exactly one 'lost' notice is queued."""
    # Uses the real Hermes environment (a temporary HERMES_HOME makes the bootstrap build a whole new dependency
    # environment in /tmp); only the checkpoint file is redirected to a temporary path.
    import json, tempfile
    with tempfile.TemporaryDirectory(dir=Path.home() / "work/tmp" if (Path.home() / "work/tmp").is_dir() else None) as tmp:
        sys.path.insert(0, str(ROOT))
        import hermes_bootstrap  # noqa: F401
        from terminal_backends import process_registry as pr
        path = Path(tmp) / "processes.json"
        pr._checkpoint_path = lambda: path
        reg = pr.ProcessRegistry()
        path.write_text(json.dumps([{"session_id": "proc_test1", "pid": 999999, "pid_scope": "host", "command": "claude -p x",
                                     "session_key": "agent:dev:discord:thread:1", "notify_on_complete": True,
                                     "started_at": 1.0}, {"session_id": "proc_test2", "pid": 999998, "pid_scope": "host",
                                     "command": "sleep 1", "session_key": "k", "notify_on_complete": False}]))
        reg.recover_from_checkpoint()
        got = []
        while not reg.completion_queue.empty():
            got.append(reg.completion_queue.get_nowait())
        assert [g["session_id"] for g in got] == ["proc_test1"], got
        assert got[0]["completion_reason"] == "lost" and got[0]["session_key"].startswith("agent:dev"), got[0]
        from agent.completion_notices.rendering import format_process_notification, process_completion_display_text
        assert "Lost" in process_completion_display_text(got), process_completion_display_text(got)
        assert format_process_notification(got[0]), "renders"
    print("process-lost-notice selftest ok")


if __name__ == "__main__":
    if "--test" in sys.argv:
        selftest()
    else:
        sys.exit(main("--check" in sys.argv))
