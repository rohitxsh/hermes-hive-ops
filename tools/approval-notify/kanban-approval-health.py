#!/usr/bin/env python3
"""Report old, unresolved approval waits on currently admitted Kanban runs."""
from contextlib import closing
import json
import math
from pathlib import Path
import re
import sqlite3
import time


MIN_AGE = 15 * 60
PROFILE = re.compile(r'[a-z0-9][a-z0-9_-]{0,63}\Z')
TASK_ID = re.compile(r't_[a-z0-9]+\Z')
SESSION_ID = re.compile(r'local-[a-f0-9]{64}\Z')
REQUEST_ID = re.compile(r'[a-f0-9]{32}\Z')
ACTIVE_SQL = '''
SELECT t.id, r.id, r.profile, t.started_at, e.created_at, e.payload
FROM tasks t JOIN task_runs r ON r.id=t.current_run_id AND r.task_id=t.id
JOIN task_events e ON e.id=(SELECT max(x.id) FROM task_events x
    WHERE x.task_id=t.id AND x.run_id=r.id AND x.kind='owner_admitted')
WHERE t.status='running' AND r.status='running' AND r.ended_at IS NULL
    AND t.assignee=r.profile AND r.claim_lock=t.claim_lock
    AND t.claim_expires>? AND r.claim_expires>? AND r.worker_pid IS NOT NULL
'''


def active_runs(db, now):
    result = {}
    for task, run, profile, _, admitted, payload in db.execute(ACTIVE_SQL, (now, now)):
        if not isinstance(profile, str) or not PROFILE.fullmatch(profile) or not TASK_ID.fullmatch(task):
            continue
        try:
            sid = json.loads(payload)['session_id']
        except (ValueError, TypeError, KeyError):
            continue
        if isinstance(sid, str) and SESSION_ID.fullmatch(sid):
            result[profile, sid] = (task, run, admitted)
    return result


def warnings(lines, active, now):
    requests, settled = {}, set()
    for line in lines:
        try:
            rec = json.loads(line)
        except (ValueError, TypeError):
            continue
        if not isinstance(rec, dict):
            continue
        ident = rec.get('id')
        if not isinstance(ident, str) or not REQUEST_ID.fullmatch(ident):
            continue
        if rec.get('event') == 'resolved':
            settled.add(ident)
        elif rec.get('event') == 'request' and rec.get('platform') == 'kanban' and rec.get('kind') == 'approval':
            profile, route, at = rec.get('profile'), rec.get('session_key'), rec.get('at')
            if not isinstance(profile, str) or not isinstance(route, str) or type(at) not in (float, int):
                continue
            if not 0 < at <= now or not math.isfinite(at):
                continue
            sid = route.rsplit(':', 1)[-1]
            if route != f'agent:{profile}:local:dm:{sid}' or (profile, sid) not in active:
                continue
            task, run, admitted = active[profile, sid]
            if admitted <= at and now - at > MIN_AGE:
                requests[ident] = (profile, task, run)
    for profile, task, run in sorted(set(value for ident, value in requests.items() if ident not in settled)):
        yield f'Kanban approval waiting over 15 min: {profile} {task} (run {run}); check prompt delivery before retrying'


def main():
    root = Path.home() / '.hermes'
    queue, board = root / 'approval-queue.jsonl', root / 'kanban.db'
    if not queue.exists():
        return
    now = time.time()
    with closing(sqlite3.connect(board.as_uri() + '?mode=ro', uri=True, timeout=1)) as db:
        active = active_runs(db, now)
        if active:
            with queue.open(encoding='utf-8', errors='replace') as lines:
                print('\n'.join(warnings(lines, active, now)), end='')


if __name__ == '__main__':
    main()
