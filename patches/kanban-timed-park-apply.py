#!/usr/bin/python3
"""Add explicit compare-and-replace of an unclaimed timed park; no lifecycle transition.

--stage DIR writes an isolated candidate; --check inspects the installed patch.
Default applies only exact anchors. Re-run after the existing reschedule patch.
"""
import argparse
import os
from pathlib import Path
import shutil
import tempfile
from datetime import date

ROOT=Path.home()/'.hermes/hermes-agent/hermes_cli'

NEW_FN='''def replace_timed_park_with_event(
    conn: sqlite3.Connection, task_id: str, *, reason: str, event_id: int, comment_id: int, author: str,
) -> bool:
    \"\"\"Replace only the exact audited future calendar park, leaving task ownership and history.\"\"\"
    import os
    import time
    from hermes_cli import kanban_db as _kb

    if os.environ.get("HERMES_KANBAN_TASK"):
        raise PermissionError("timed park replacement is operator-only")
    if not reason or not reason.strip() or parse_scheduled_marker(reason)[0] is not None:
        raise ValueError("replacement requires a nonempty event reason with no scheduled-until marker")
    with _kb.write_txn(conn):
        row = conn.execute(
            "SELECT scheduled_until FROM tasks WHERE id=? AND status='scheduled' AND current_run_id IS NULL "
            "AND claim_lock IS NULL AND claim_expires IS NULL AND worker_pid IS NULL", (task_id,),
        ).fetchone()
        parks = conn.execute(
            "SELECT id,kind,payload,run_id FROM task_events WHERE task_id=? "
            "AND kind IN ('scheduled','blocked','block_loop_detected','unblocked') ORDER BY id DESC LIMIT 2",
            (task_id,),
        ).fetchall()
        latest = parks[0] if parks else None
        newest_comment = conn.execute("SELECT coalesce(max(id),0) FROM task_comments WHERE task_id=?", (task_id,)).fetchone()[0]
        now = int(time.time())
        if (row is None or row[0] is None or row[0] <= now or latest is None or latest[0] != event_id
                or latest[1] != "scheduled" or newest_comment != comment_id):
            return False
        payload = json.loads(latest[2] or "{}")
        original = latest
        old = payload.get("reason")
        if not isinstance(old, str) or parse_scheduled_marker(old)[1] != row[0]:
            # A reason-only operator re-park did not change the persisted timer.
            if (latest[3] is not None or set(payload) != {"reason"} or not isinstance(old, str)
                    or not old.strip() or parse_scheduled_marker(old)[0] is not None or len(parks) != 2
                    or parks[1][1] != "scheduled"):
                return False
            original = parks[1]
            prior = json.loads(original[2] or "{}")
            prior_reason = prior.get("reason")
            if (prior.get("scheduled_until") != row[0] or not isinstance(prior_reason, str)
                    or parse_scheduled_marker(prior_reason)[1] != row[0]):
                return False
        conn.execute("UPDATE tasks SET scheduled_until=NULL WHERE id=?", (task_id,))
        _kb.add_comment(conn, task_id, author, f"SCHEDULED: {reason}")
        audit = {"reason": reason, "replaces_park_event": event_id}
        if original[0] != event_id:
            audit["replaces_timer_event"] = original[0]
        _kb._append_event(conn, task_id, "scheduled", audit)
        return True


'''
OLD_HANDLER='''    from hermes_cli.kanban_db_schedule import resolve_deadline

    reason = _joined_words(args.reason)
    until = getattr(args, "until", None)
    try:
'''
NEW_HANDLER='''    from hermes_cli.kanban_db_schedule import replace_timed_park_with_event, resolve_deadline

    reason = _joined_words(args.reason)
    until = getattr(args, "until", None)
    replace = getattr(args, "replace_timed_park", None)
    if replace is not None:
        if (os.environ.get("HERMES_KANBAN_TASK") or until is not None or getattr(args, "ids", None)
                or not reason or replace[0] <= 0 or replace[1] < 0):
            return _err("kanban schedule: --replace-timed-park requires one task and an event reason, no --until")
        try:
            with kbc.connect_closing() as conn:
                ok = replace_timed_park_with_event(conn, args.task_id, reason=reason,
                        event_id=replace[0], comment_id=replace[1], author=_profile_author())
        except (PermissionError, ValueError) as e:
            return _err(f"kanban schedule: {e}")
        return _ok_or_err(ok, "park, comment, deadline or ownership changed; nothing written", "Replaced timed park; remains Scheduled")
    try:
'''
PARSER='''        _bulk_ids("schedule"),
'''
NEW_PARSER='''        _arg("--replace-timed-park", metavar=("PARK_EVENT_ID", "LAST_COMMENT_ID"), type=int, nargs=2,
             help="Operator only: replace the exact future timed park with an event wait; keep Scheduled."),
'''+PARSER

CHANGES={
    'kanban_db_schedule.py':('def schedule_task(\n',NEW_FN+'def schedule_task(\n','def replace_timed_park_with_event('),
    'kanban.py':(OLD_HANDLER,NEW_HANDLER,'replace = getattr(args, "replace_timed_park", None)'),
    'kanban_parser.py':(PARSER,NEW_PARSER,'_arg("--replace-timed-park"'),
}

def atomic(path, data):
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=path.parent,delete=False) as tmp:
        tmp.write(data)
    shutil.copymode(path,tmp.name)
    os.replace(tmp.name,path)


def main():
    p=argparse.ArgumentParser()
    arg=p.add_mutually_exclusive_group()
    arg.add_argument('--stage',type=Path)
    arg.add_argument('--check',action='store_true')
    args=p.parse_args()
    candidates={}
    for name,(old,new,mark) in CHANGES.items():
        f=ROOT/name
        s=f.read_text(encoding='utf-8')
        if mark in s:
            assert s.count(new)==1, f'incomplete or drifted patch: {f}'
            fixed=s
        else:
            if args.check:
                raise SystemExit(f'missing: {f}')
            assert s.count(old)==1, f'changed anchor: {f}'
            fixed=s.replace(old,new)
        compile(fixed,str(f),'exec')
        candidates[f]=s,fixed
    for f,(original,fixed) in candidates.items():
        if args.stage:
            args.stage.mkdir(parents=True,exist_ok=True)
            (args.stage/f.name).write_text(fixed,encoding='utf-8')
        elif not args.check and fixed!=original:
            assert f.read_text(encoding='utf-8')==original, f'changed since compilation: {f}'
            backup=f.with_name(f.name+'.bak-'+date.today().isoformat())
            if backup.exists() and backup.read_text(encoding='utf-8')!=original:
                backup=f.with_name(f.name+'.bak-'+date.today().isoformat()+'-before-timed-park')
            if not backup.exists():
                shutil.copy2(f,backup)
            assert backup.read_text(encoding='utf-8')==original
            atomic(f,fixed)
    print('timed park native patch: ok')

if __name__=='__main__':
    main()
