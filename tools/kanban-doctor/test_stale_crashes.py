#!/usr/bin/python3
"""Local doctor consumer regression; synthetic read-only DB, no routing/network."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch

TARGET = os.environ.get('DOCTOR_TARGET', str(Path(__file__).with_name('kanban-doctor')))
loader = importlib.machinery.SourceFileLoader('doctor_stale_test', TARGET)
spec = importlib.util.spec_from_loader(loader.name, loader)
doctor = importlib.util.module_from_spec(spec)
loader.exec_module(doctor)

class StaleCrashTests(unittest.TestCase):
    def filtered(self, *, status='scheduled', outcome='scheduled', code=0,
                 error=None, ended=100, worker=True, schedule=True,
                 newer_crash=False, other=False, worker_time=101):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / 'fixture.db'
            c = sqlite3.connect(db)
            c.executescript('''CREATE TABLE tasks (id,status);
                CREATE TABLE task_runs (id INTEGER PRIMARY KEY,task_id,status,outcome,started_at,ended_at,error);
                CREATE TABLE task_events (id INTEGER PRIMARY KEY,task_id,run_id,kind,created_at,payload);''')
            c.execute('INSERT INTO tasks VALUES (?,?)', ('fixture',status))
            for rid in (1,2):
                c.execute('INSERT INTO task_runs VALUES (?,?,?,?,?,?,?)', (rid,'fixture','crashed','crashed',rid,rid+1,'old crash'))
            c.execute('INSERT INTO task_runs VALUES (?,?,?,?,?,?,?)', (3,'fixture',outcome,outcome,90,ended,error))
            if schedule:
                c.execute('INSERT INTO task_events VALUES (?,?,?,?,?,?)', (1,'fixture',3,'scheduled',100,'{}'))
            if worker:
                c.execute('INSERT INTO task_events VALUES (?,?,?,?,?,?)', (2,'fixture',3,'worker_result',worker_time,json.dumps({'exit_code':code})))
            if newer_crash:
                c.execute('INSERT INTO task_runs VALUES (?,?,?,?,?,?,?)', (4,'fixture','crashed','crashed',110,120,'new crash'))
            c.commit(); c.close()
            before = db.read_bytes()
            diags = [{'kind':'repeated_crashes'}] + ([{'kind':'repeated_failures'}] if other else [])
            payload = [{'task_id':'fixture','diagnostics':diags}, {'task_id':None,'diagnostics':[]}]
            with patch.object(doctor, 'DB', str(db)), patch.object(doctor.subprocess, 'run', return_value=subprocess.CompletedProcess([],0,json.dumps(payload),'')):
                result = doctor.diagnostics()
            self.assertEqual(before, db.read_bytes(), 'diagnostic consumer mutated database')
            return result

    def test_confirmed_clean_scheduled_run_breaks_historical_crash_alert(self):
        self.assertEqual(self.filtered(), {None: ''})

    def test_nonzero_exit_keeps_crash_alert(self):
        self.assertIn('repeated_crashes', self.filtered(code=1)['fixture'])

    def test_missing_worker_result_keeps_crash_alert(self):
        self.assertIn('repeated_crashes', self.filtered(worker=False)['fixture'])

    def test_missing_scheduled_event_keeps_crash_alert(self):
        self.assertIn('repeated_crashes', self.filtered(schedule=False)['fixture'])

    def test_newer_crash_keeps_alert(self):
        self.assertIn('repeated_crashes', self.filtered(newer_crash=True)['fixture'])

    def test_other_diagnostics_are_preserved(self):
        self.assertEqual(self.filtered(other=True), {'fixture':'repeated_failures', None:''})

    def test_unfinished_or_error_run_keeps_alert(self):
        for kwargs in ({'ended':None}, {'error':'failure'}, {'outcome':'blocked'}):
            with self.subTest(kwargs=kwargs):
                self.assertIn('repeated_crashes', self.filtered(**kwargs)['fixture'])

    def test_other_task_status_keeps_alert(self):
        for status in ('triage','blocked','ready','review','running'):
            with self.subTest(status=status):
                self.assertIn('repeated_crashes', self.filtered(status=status)['fixture'])

    def test_ambiguous_exit_codes_keep_alert(self):
        for code in (False,True,'0',None):
            with self.subTest(code=code):
                self.assertIn('repeated_crashes', self.filtered(code=code)['fixture'])

    def test_worker_event_before_terminal_keeps_alert(self):
        self.assertIn('repeated_crashes', self.filtered(worker_time=99)['fixture'])

    def test_missing_database_keeps_alert(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertFalse(doctor.confirmed_clean_schedule(str(Path(directory)/'absent.db'), 'fixture'))
            self.assertFalse((Path(directory)/'absent.db').exists())

    def test_missing_schema_keeps_alert(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory)/'empty.db'
            sqlite3.connect(db).close()
            self.assertFalse(doctor.confirmed_clean_schedule(str(db), 'fixture'))

if __name__ == '__main__':
    unittest.main()
