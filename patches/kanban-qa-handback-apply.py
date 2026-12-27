#!/usr/bin/env python3
"""Let the recorded reviewer return a same-card review handoff with request_changes from a ready-claimed run.

Native request_changes only accepts a run claimed from `review`. A reviewer run
that parks in `scheduled` (for example waiting on hosted CI) wakes as `ready`,
so its next run is claimed from `ready` and the native return is refused; the
reviewer then falls back to a block, which the block-loop guard sends to
triage. This accepts such a run only when its profile is the reviewer named on
the latest review_requested handoff, that handoff names a different
implementer, and nothing has closed that review since (changes_requested,
review_reopened or completed). Block-loop accounting is untouched.
"""
import argparse
import ast
from pathlib import Path
import os
import shutil
import tempfile

TARGET = 'hermes_cli/kanban_db.py'
GUARD_BEFORE = '''        if claimed_payload.get("source_status") != "review":
            return False, "active run was not claimed from review"
'''
GUARD_AFTER = '''        # local patch (2026-12-03): same-card reviewer handback from a ready claim
        if claimed_payload.get("source_status") != "review" and not _open_handoff_reviewer_run(
                conn, task_id, current_run_id):
            return False, "active run was not claimed from review"
'''
HELPER_BEFORE = '''def request_changes(
    conn: sqlite3.Connection, task_id: str, *, reason: str, expected_run_id: Optional[int] = None,
'''
HELPER_AFTER = '''def _open_handoff_reviewer_run(conn: sqlite3.Connection, task_id: str, run_id: int) -> bool:
    """local patch (2026-12-03): True when run ``run_id`` belongs to the reviewer
    recorded on the latest ``review_requested`` handoff, that handoff names a
    different implementer, and no changes_requested/review_reopened/completed
    event closed it since. A reviewer woken from ``scheduled`` is claimed from
    ``ready``, which alone must not strand the same-card handback."""
    handoff = conn.execute(
        "SELECT id, payload FROM task_events WHERE task_id = ? AND kind = 'review_requested' "
        "ORDER BY id DESC LIMIT 1", (task_id,),
    ).fetchone()
    run = conn.execute("SELECT profile FROM task_runs WHERE id = ? AND task_id = ?", (int(run_id), task_id)).fetchone()
    if handoff is None or run is None:
        return False
    payload = _json_dict(handoff["payload"])
    profile = _nonblank_str(run["profile"])
    implementer = _nonblank_str(payload.get("implementer"))
    if profile is None or implementer is None or implementer == profile or payload.get("reviewer") != profile:
        return False
    return conn.execute(
        "SELECT 1 FROM task_events WHERE task_id = ? AND id > ? "
        "AND kind IN ('changes_requested', 'review_reopened', 'completed') LIMIT 1",
        (task_id, handoff["id"]),
    ).fetchone() is None


''' + HELPER_BEFORE
PAIRS = ((HELPER_BEFORE, HELPER_AFTER), (GUARD_BEFORE, GUARD_AFTER))


def apply_text(text):
    if all(text.count(new) == 1 for _, new in PAIRS) and text.count(GUARD_BEFORE) == 0:
        return text
    result = text
    for old, new in PAIRS:
        if result.count(old) != 1 or new in result:
            raise ValueError('unexpected request_changes source; review before porting')
        result = result.replace(old, new, 1)
    ast.parse(result)
    undone = result
    for old, new in reversed(PAIRS):
        undone = undone.replace(new, old, 1)
    assert undone == text, 'unrelated source changed'
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path.home() / '.hermes/hermes-agent')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--candidate', type=Path)
    mode.add_argument('--check', action='store_true')
    parser.add_argument('--backup', type=Path)
    args = parser.parse_args()
    target = args.root / TARGET
    prior = target.read_text()
    if args.check:
        if apply_text(prior) != prior:
            parser.exit(1, f'local Kanban QA handback patch missing: {target.name}\n')
        print('local Kanban QA handback patch present')
        return
    updated = apply_text(prior)
    if args.candidate:
        with args.candidate.open('x') as output:
            output.write(updated)
        print('candidate staged only')
    elif updated != prior:
        if not args.backup or args.backup.read_bytes() != target.read_bytes():
            parser.error('pass the exact preserved --backup before applying')
        with tempfile.NamedTemporaryFile('w', dir=target.parent, delete=False) as temp:
            temp.write(updated)
        try:
            shutil.copymode(target, temp.name)
            if target.read_text() != prior:
                raise RuntimeError('target changed during apply')
            os.replace(temp.name, target)
        finally:
            Path(temp.name).unlink(missing_ok=True)
        print('installed same-card reviewer handback for ready-claimed runs')
    else:
        print('already installed; no change')


if __name__ == '__main__':
    main()
