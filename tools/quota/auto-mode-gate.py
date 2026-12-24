#!/usr/bin/python3
"""Monitor for a profile's hourly "Auto mode" job: Hermes runs the model only when this output changes.

`automode on` copies it to <profile home>/scripts/. Output: one line per open card of the profile and its <name>-*
team with its latest meaningful event and comment, plus a 4-hour heartbeat so a quiet board still gets a look.
PR approvals, reviews and merges show up here too: `attention pr-resume` writes them to the card that waits for them.
No model calls; no timestamps except the heartbeat block, so an unchanged board gives identical text.
"""
import datetime
import os
import sqlite3
import sys

NOISE = ("heartbeat", "respawn_guarded", "worker_bound", "worker_result", "spawned", "owner_admitted",
         "dependency_wait", "claimed", "skipped_nonspawnable")


def board(db, profile, now):
    marks = ",".join("?" * len(NOISE))
    rows = db.execute(
        "select t.id, t.status, t.assignee, "
        f"(select max(e.id) from task_events e where e.task_id = t.id and e.kind not in ({marks})), "
        "(select max(c.id) from task_comments c where c.task_id = t.id) "
        "from tasks t where t.status not in ('done', 'archived') order by t.id", NOISE)
    lines = [f"{tid} {status} {who} e{event or 0} c{comment or 0}" for tid, status, who, event, comment in rows
             if who == profile or (who or "").startswith(profile + "-")]
    return "\n".join([*lines, f"heartbeat {now:%Y-%m-%d} block {now.hour // 4}"])


def selftest():
    db = sqlite3.connect(":memory:")
    db.executescript("""create table tasks(id, status, assignee); create table task_events(id, task_id, kind);
        create table task_comments(id, task_id);
        insert into tasks values('t_1','ready','acme'),('t_2','running','acme-dev'),('t_3','ready','acmeold'),
                                ('t_4','done','acme'),('t_5','ready',null);""")
    at = datetime.datetime(2026, 1, 2, 5)
    first = board(db, "acme", at)
    assert [line.split()[0] for line in first.splitlines()] == ["t_1", "t_2", "heartbeat"]
    db.execute("insert into task_events values(7,'t_2','heartbeat')")
    assert board(db, "acme", at.replace(hour=7)) == first           # a worker's heartbeat is no change
    assert board(db, "acme", at.replace(hour=8)) != first           # the 4-hour block is
    db.execute("insert into task_comments values(8,'t_1')")
    assert board(db, "acme", at) != first
    print("selftest ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["selftest"]:
        selftest()
    else:
        home = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # <profile home>/scripts/<this file>
        kanban = os.path.expanduser("~/.hermes/kanban.db")
        with sqlite3.connect(f"file:{kanban}?mode=ro", uri=True, timeout=10) as con:
            print(board(con, os.path.basename(home), datetime.datetime.now()))
