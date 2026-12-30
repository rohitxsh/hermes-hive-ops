"""Drive the query-only monitor against a disposable exact-shaped board."""
from contextlib import closing
import importlib.util
import json
from pathlib import Path
import sqlite3
import unittest

spec = importlib.util.spec_from_file_location('approval_health', Path(__file__).with_name('kanban-approval-health.py'))
health = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health)


class ApprovalHealth(unittest.TestCase):
    now = 6000
    sid = 'local-' + 'a' * 64
    prompt = {'event': 'request', 'kind': 'approval', 'platform': 'kanban', 'profile': 'team-devops',
              'session_key': 'agent:team-devops:local:dm:' + sid, 'at': 5000, 'id': 'a' * 32,
              'prompt': 'synthetic forbidden-to-report prompt body'}

    def read(self, rows, *, task_state='running', run_state='running', lease=7000, admitted=4999,
             task_lock='claim', run_lock='claim'):
        with closing(sqlite3.connect(':memory:')) as db:
            db.executescript('''
            CREATE TABLE tasks(id,status,current_run_id,assignee,started_at,claim_lock,claim_expires);
            CREATE TABLE task_runs(id,task_id,profile,status,ended_at,worker_pid,claim_lock,claim_expires);
            CREATE TABLE task_events(id,run_id,task_id,kind,created_at,payload);
            ''')
            db.execute('INSERT INTO tasks VALUES (?,?,?,?,?,?,?)',
                       ('t_synthetic', task_state, 8, 'team-devops', 4998, task_lock, lease))
            db.execute('INSERT INTO task_runs VALUES (?,?,?,?,?,?,?,?)',
                       (8, 't_synthetic', 'team-devops', run_state, None, 123, run_lock, lease))
            db.execute('INSERT INTO task_events VALUES (?,?,?,?,?,?)',
                       (23, 8, 't_synthetic', 'owner_admitted', admitted, json.dumps({'session_id': self.sid})))
            db.execute('PRAGMA query_only=ON')
            before = db.total_changes
            result = list(health.warnings([json.dumps(row) for row in rows] + ['{incomplete'],
                                          health.active_runs(db, self.now), self.now))
            self.assertEqual(db.total_changes, before)
            return result

    def test_one_alert_with_no_prompt_text(self):
        self.assertEqual(self.read([self.prompt, self.prompt | {'id': 'b' * 32}]), [
            'Kanban approval waiting over 15 min: team-devops t_synthetic (run 8); check prompt delivery before retrying'])

    def test_settled_approval_ignored(self):
        self.assertEqual(self.read([self.prompt, {'event': 'resolved', 'id': self.prompt['id']}]), [])

    def test_other_inputs_wrong_sessions_and_exact_age_ignored(self):
        self.assertEqual(self.read([self.prompt | fields for fields in [
            {'platform': 'discord'}, {'kind': 'clarify'}, {'at': 5100}, {'at': 8000}, {'at': 'bad'},
            {'at': float('nan')}, {'session_key': 'agent:team-devops:local:dm:other'}, {'profile': 'team-dev'},
        ]]), [])

    def test_closed_stale_or_wrong_claim_not_alerted(self):
        for override in ({'task_state': 'scheduled'}, {'run_state': 'done'}, {'lease': self.now},
                         {'admitted': self.prompt['at']+1}, {'run_lock': 'stale'}):
            self.assertEqual(self.read([self.prompt], **override), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
