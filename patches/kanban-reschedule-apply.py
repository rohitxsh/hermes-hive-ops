#!/usr/bin/python3
"""Local Hermes patch (2026-11-18): `hermes kanban schedule <id> "<reason>"` on a card that is already scheduled
returned "cannot schedule", so an admin could not correct a stale wait reason (or add SCHEDULED_UNTIL) without
`unblock` + `schedule`, which lets the dispatcher claim the card in between. With this patch a scheduled card can be
re-parked with a new reason: a new "scheduled" event is written (no run, status or claim change). Workers are
unaffected: their kanban_schedule passes their run id, and that path is unchanged.
The new reason also decides the wake-up time, like a normal park (2026-12-30): its SCHEDULED_UNTIL is stored, and a reason
without one clears the old time. Before, the old time stayed, so a card moved from a date to an event still woke on the date.
Idempotent; `--check` only reports; `--test` runs a functional self-test on a temporary board with Hermes's venv
python. Re-run after `hermes update`."""
import shutil
import sys
import tempfile
from contextlib import closing
from pathlib import Path

ROOT = Path.home() / ".hermes/hermes-agent"
F = ROOT / "hermes_cli/kanban_db_schedule.py"   # v1.0.0 moved schedule_task here
TAG = ".bak-2026-11-18-reschedule"
MARK = "local patch (2026-11-18): re-park a scheduled task with a new reason"
OLD = ('            params.append(int(expected_run_id))\n'
       '        if conn.execute(sql, params).rowcount != 1:\n'
       '            return False\n'
       '        run_id = _kb._end_or_synthesize_run(\n'
       '            conn, task_id, outcome="scheduled"')
NEW = ('            params.append(int(expected_run_id))\n'
       '        if conn.execute(sql, params).rowcount != 1:\n'
       f'            # {MARK} (admin CLI/dashboard only: workers pass their run id)\n'
       '            if expected_run_id is None and reason and conn.execute(\n'
       '                    "SELECT 1 FROM tasks WHERE id = ? AND status = \'scheduled\'", (task_id,)).fetchone():\n'
       '                conn.execute("UPDATE tasks SET scheduled_until = ? WHERE id = ?", (deadline, task_id))\n'
       '                _kb._append_event(conn, task_id, "scheduled", {\n'
       '                    "reason": reason, **({"scheduled_until": deadline} if deadline is not None else {})})\n'
       '                return True\n'
       '            return False\n'
       '        run_id = _kb._end_or_synthesize_run(\n'
       '            conn, task_id, outcome="scheduled"')

# The body before 2026-12-30, which kept the old wake-up time; an installed copy is upgraded in place.
BEFORE = ('                _kb._append_event(conn, task_id, "scheduled", {"reason": reason})\n'
          '                return True\n')
AFTER = NEW[NEW.index('                conn.execute("UPDATE tasks SET scheduled_until'):NEW.index('            return False\n')]


def selftest():
    sys.path.insert(0, str(ROOT))
    from hermes_cli import kanban_db as kb
    from hermes_cli import kanban_db_connect as kbc
    # The board is shared across profile homes. Pin a new database explicitly,
    # regardless of inherited board selection, and close it before cleaning up.
    with tempfile.TemporaryDirectory(prefix="kb-resched-") as tmp:
        with closing(kbc.connect(db_path=Path(tmp) / "kanban.db")) as conn:
            t = kb.create_task(conn, title="x", assignee="ops")
            assert kb.schedule_task(conn, t, reason="first") is True
            assert kb.schedule_task(conn, t, reason="second SCHEDULED_UNTIL=2030-01-01") is True   # the fix
            assert kb.get_task(conn, t).status == "scheduled" and kb.claim_task(conn, t) is None
            ev = [r[0] for r in conn.execute("select payload from task_events where task_id=? and kind='scheduled' "
                                             "order by id", (t,))]
            assert len(ev) == 2 and "second" in ev[-1], ev
            until = lambda: conn.execute("select scheduled_until from tasks where id=?", (t,)).fetchone()[0]
            assert until() and '"scheduled_until"' in ev[-1], (until(), ev)      # a new time is stored
            assert kb.schedule_task(conn, t, reason="waiting for t_other to finish") is True
            assert until() is None                                              # an event wait clears the old time
            assert kb.schedule_task(conn, t, reason="") is False                 # no reason: unchanged refusal
            assert kb.schedule_task(conn, t, reason="w", expected_run_id=1) is False  # worker path unchanged
            assert kb.schedule_task(conn, "t_missing0", reason="r") is False
    print("selftest ok 8 cases")


s = F.read_text(encoding="utf-8")
if "--check" in sys.argv:
    ok = MARK in s and BEFORE not in s
    print("ok" if ok else "missing")
    sys.exit(0 if ok else 1)
if "--test" in sys.argv:
    selftest()
    sys.exit(0)
if MARK not in s or BEFORE in s:
    old, new = (BEFORE, AFTER) if MARK in s else (OLD, NEW)
    assert s.count(old) == 1, "kanban_db.schedule_task anchor not found once; upstream changed, patch by hand"
    s = s.replace(old, new)
    compile(s, str(F), "exec")
    if not Path(str(F) + TAG).exists():
        shutil.copy2(F, str(F) + TAG)
    F.write_text(s, encoding="utf-8")
    print("patched", F)
print("ok")
