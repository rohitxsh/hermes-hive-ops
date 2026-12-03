#!/usr/bin/python3
"""Scheduled clock-rollover regression; synthetic SQLite only, no live board access."""
from contextlib import closing
import os
from pathlib import Path
import runpy
import sqlite3
import tempfile
import unittest

TARGET = os.environ.get('DOCTOR_TARGET', str(Path(__file__).with_name('kanban-doctor')))
CONFIRMED = runpy.run_path(TARGET)['confirmed_clean_schedule']


class ScheduleSecondBoundaryTests(unittest.TestCase):
    def check_park(self, expected, *, ended=100, park=101, stamp=105, park_id=12,
                   result_id=14, status='scheduled', kind='scheduled', error=None,
                   payload='{"exit_code": 0}', result_run=7, active=False, newer=False):
        with tempfile.TemporaryDirectory(prefix='doctor-clock-') as root:
            db = Path(root) / 'board.db'
            with closing(sqlite3.connect(db)) as conn, conn:
                conn.executescript('''
                    CREATE TABLE tasks (id,status,block_kind,current_run_id,claim_lock,worker_pid);
                    CREATE TABLE task_runs (id INTEGER PRIMARY KEY,task_id,status,outcome,started_at,ended_at,error);
                    CREATE TABLE task_events (id INTEGER PRIMARY KEY,task_id,run_id,kind,created_at,payload);
                ''')
                conn.execute('INSERT INTO tasks VALUES (?,?,?,?,?,?)', ('x',status,'capability',7 if active else None,None,None))
                conn.execute('INSERT INTO task_runs VALUES (?,?,?,?,?,?,?)', (7,'x',status,status,90,ended,error))
                event_payload = '{"kind":"capability","source_status":"ready"}' if kind == 'blocked' else '{}'
                if park_id is not None:
                    conn.execute('INSERT INTO task_events VALUES (?,?,?,?,?,?)',(park_id,'x',7,kind,park,event_payload))
                if result_id is not None:
                    conn.execute('INSERT INTO task_events VALUES (?,?,?,?,?,?)',(result_id,'x',result_run,'worker_result',stamp,payload))
                if newer:
                    conn.execute('INSERT INTO task_runs VALUES (8,?,?,?,?,?,?)',('x','crashed','crashed',110,120,'error'))
            snapshot = db.read_bytes()
            self.assertIs(CONFIRMED(str(db), 'x'), expected)
            self.assertEqual(db.read_bytes(), snapshot)

    def test_one_second_rollover_with_later_same_run_exit_is_clean(self):
        self.check_park(True)

    def test_same_timestamp_requires_later_worker_event_id(self):
        self.check_park(True, stamp=101)
        self.check_park(False, stamp=101, result_id=10)

    def test_original_same_second_schedule_still_clean(self):
        self.check_park(True, park=100)

    def test_invalid_clock_or_event_order_retains_alert(self):
        for changes in ({'park':102}, {'stamp':100}, {'result_id':10}):
            with self.subTest(changes=changes):
                self.check_park(False, **changes)

    def test_ambiguous_run_evidence_retains_alert(self):
        for changes in ({'park_id':None}, {'result_id':None}, {'result_run':6},
                        {'active':True}, {'newer':True}, {'error':'worker failed'}):
            with self.subTest(changes=changes):
                self.check_park(False, **changes)

    def test_only_integer_zero_exit_is_clean(self):
        for payload in ('{"exit_code": 1}', '{"exit_code": false}', '{"exit_code": "0"}'):
            with self.subTest(payload=payload):
                self.check_park(False, payload=payload)

    def test_capability_stop_only_accepts_original_clock_order(self):
        self.check_park(False, status='blocked', kind='blocked')
        self.check_park(True, status='blocked', kind='blocked', park=100)


if __name__ == '__main__':
    unittest.main()
