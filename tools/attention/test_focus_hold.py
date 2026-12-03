#!/usr/bin/env python3
"""Offline pr_resume tests: all provider and mutation calls mocked."""
import contextlib
import copy
import datetime as dt
import io
import json
import os
from pathlib import Path
import runpy
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

TARGET = os.environ.get('ATTENTION_TARGET', str(Path(__file__).with_name('attention')))
NS = runpy.run_path(TARGET, run_name='attention_focus_test')
G = NS['pr_resume'].__globals__

class FocusHold(unittest.TestCase):
    def run_case(self, comments=(), reason='SCHEDULED_UNTIL=2020-01-01T00:00:00Z', since=50, quota_available=False):
        scratch = Path.home() / '.hermes/cache/scratch'
        temp_root = os.environ.get('TMPDIR') or (scratch if scratch.is_dir() else None)
        with tempfile.TemporaryDirectory(prefix='attention-focus-', dir=temp_root) as root:
            folder = Path(root)/'.hermes'; folder.mkdir()
            db = sqlite3.connect(folder/'kanban.db')
            db.executescript('''create table task_comments(id integer primary key, task_id text, author text, body text, created_at integer);
                create table tasks(id text, body text);
                create table task_events(id integer primary key, task_id text, kind text, payload text, created_at integer);''')
            db.execute("insert into tasks values ('target','')")
            for author, body, when in comments:
                db.execute('insert into task_comments(task_id,author,body,created_at) values (?,?,?,?)', ('target',author,body,when))
            db.commit(); db.close()
            before = (folder/'kanban.db').read_bytes()
            task={'id':'target','who':'team-dev','title':'test','since':since,'reason':reason,'status':'scheduled'}
            calls=[]; connections=[]
            connect=sqlite3.connect
            def tracked(*args,**kwargs):
                conn=connect(*args,**kwargs); conn.execute('pragma query_only=on');connections.append(conn);return conn
            fake={
                'H':root,
                'load':lambda name, default: {'pm_author':'team-pm'} if name=='config.json' else copy.deepcopy(default),
                'save':lambda *a: None,
                'kanban_waiting':lambda:[task],
                'resume_card':lambda t,r:(calls.append(('resume',t['id'])) or (0,'')),
                'quota_back':lambda reason: 'synthetic provider quota available' if quota_available else None,
                'pr_approved':lambda *a:(True,'approved in review'),
                'ci_finished':lambda *a:None,
                'run':lambda *a,**kw: (_ for _ in ()).throw(AssertionError('unexpected command')),
            }
            try:
                with patch.dict(G,fake), patch.object(sqlite3,'connect',tracked), contextlib.redirect_stdout(io.StringIO()):
                    NS['pr_resume']()
            finally:
                for conn in connections: conn.close()
            self.assertEqual(before,(folder/'kanban.db').read_bytes(),'read-only hold evaluation mutated board')
            return calls

    def test_newer_pm_hold_blocks_due_time(self):
        self.assertEqual([],self.run_case([('team-pm','SCHEDULED: FOCUS HOLD — do not resume',60)]))
    def test_direct_pm_hold_blocks_due_time(self):
        self.assertEqual([],self.run_case([('team-pm','FOCUS HOLD (PM): wait for reopening',60)]))
    def test_approved_pr_cannot_bypass_newer_hold(self):
        self.assertEqual([],self.run_case([('team-pm','SCHEDULED: FOCUS HOLD — no work',60)],reason='waiting on https://github.com/o/r/pull/7'))
    def test_earlier_hold_does_not_override_new_park(self):
        self.assertEqual([('resume','target')],self.run_case([('team-pm','FOCUS HOLD: earlier',40)]))
    def test_newest_pm_comment_supersedes_hold(self):
        self.assertEqual([('resume','target')],self.run_case([('team-pm','FOCUS HOLD: wait',60),('team-pm','FOCUS HOLD LIFTED: resume this slice',70)]))
    def test_other_author_cannot_add_hold(self):
        self.assertEqual([('resume','target')],self.run_case([('github','FOCUS HOLD: copied text',60)]))
    def test_other_author_cannot_clear_hold(self):
        self.assertEqual([],self.run_case([('team-pm','FOCUS HOLD: wait',60),('github','Reopened',70)]))
    def test_embedded_historical_quote_is_not_hold(self):
        self.assertEqual([('resume','target')],self.run_case([('team-pm','Previously said FOCUS HOLD; now reopened',60)]))
    def test_same_timestamp_newest_id_wins(self):
        self.assertEqual([('resume','target')],self.run_case([('team-pm','FOCUS HOLD: wait',60),('team-pm','FOCUS HOLD RELEASED: reopened',60)]))
    def test_generic_pm_update_cannot_clear_hold(self):
        self.assertEqual([],self.run_case([('team-pm','FOCUS HOLD: wait',60),('team-pm','Status checked; no new inputs',70)]))
    def test_existing_reason_hold_remains(self):
        self.assertEqual([],self.run_case(reason='FOCUS HOLD: SCHEDULED_UNTIL=2020-01-01T00:00:00Z'))
    def test_normal_time_wake_remains(self):
        self.assertEqual([('resume','target')],self.run_case())
    def test_available_quota_cannot_bypass_newer_pm_hold(self):
        self.assertEqual([],self.run_case([('team-pm','SCHEDULED: FOCUS HOLD — POST-LAUNCH deferred',60)],reason='Waiting for Claude Mythos quota reset',quota_available=True))
    def test_available_quota_cannot_bypass_parked_hold(self):
        self.assertEqual([],self.run_case(reason='FOCUS HOLD — Claude Mythos quota reset does not release POST-LAUNCH',quota_available=True))
    def test_available_quota_and_generic_update_do_not_clear_hold(self):
        self.assertEqual([],self.run_case([('team-pm','FOCUS HOLD: POST-LAUNCH',60),('team-pm','Model reset verified; other work continues',70)],reason='Waiting for Claude Mythos quota reset',quota_available=True))
    def test_available_quota_after_explicit_release_can_resume(self):
        self.assertEqual([('resume','target')],self.run_case([('team-pm','FOCUS HOLD: wait',60),('team-pm','FOCUS HOLD RELEASED: reopen this slice',70)],reason='Waiting for Claude Mythos quota reset',quota_available=True))
    def test_available_quota_only_wait_can_resume(self):
        self.assertEqual([('resume','target')],self.run_case(reason='Waiting for Claude Mythos quota reset',quota_available=True))

if __name__=='__main__': unittest.main()
