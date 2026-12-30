"""Offline replay of an edited QA verdict cited by a PM decision and owned by Dev."""
import importlib.machinery
import importlib.util
import json
import sqlite3
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch


source = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name('attention')
loader = importlib.machinery.SourceFileLoader('attention_under_test', str(source))
spec = importlib.util.spec_from_loader(loader.name, loader)
a = importlib.util.module_from_spec(spec)
loader.exec_module(a)

repo = 'acme/app'
url = f'https://github.com/{repo}/pull/48#issuecomment-1'
parked = int(a.dt.datetime.fromisoformat('2026-12-23T23:00:00+00:00').timestamp())
note = dict(node_id='C_round2', author_association='COLLABORATOR', created_at='2026-12-23T22:54:35Z',
            updated_at='2026-12-23T23:38:30Z', html_url=url,
            body='QA round 2 — changes requested\n\nSeparately, two nonblocking observations.')

with tempfile.TemporaryDirectory() as home:
    path = Path(home) / '.hermes' / 'kanban.db'
    path.parent.mkdir()
    with sqlite3.connect(path) as db:
        db.executescript('''
            create table tasks(id, assignee, title, block_kind, status, priority, model_override, body);
            create table task_comments(id, task_id, author, body, created_at);
            create table task_events(id integer primary key, task_id, kind, payload, created_at);
            create table task_links(parent_id, child_id);
        ''')
        for tid, who, reason, status in (
            ('pm-hold', 'pm', 'PM NO-GO: both Low observations from PR #48 round 2 are deferred.', 'scheduled'),
            ('assessment', 'team-architect', 'Waiting for independent source QA on PR #48.', 'todo'),
            ('dev', 'team-dev', 'Waiting for independent source QA on PR #48.', 'scheduled'),
            ('other-role', 'team-dev', 'PM NO-GO: old note. Current PR #48.', 'scheduled'),
            ('pm-open', 'pm', 'Waiting for independent source QA on PR #48. Earlier PM NO-GO was lifted.', 'scheduled'),
        ):
            db.execute('insert into tasks values (?, ?, ?, null, ?, 0, null, ?)', (tid, who, tid, status, ''))
            db.execute('insert into task_events values (null, ?, ?, ?, ?)', (tid, status, json.dumps({'reason': reason}), parked))
            db.execute('insert into task_events values (null, ?, ?, ?, ?)',
                       (tid, 'worker_result', json.dumps({'last_output': f'Reference: {url}'}), parked))
        db.execute("insert into task_links values ('pm-hold', 'assessment')")
    calls = []

    def gh_only(cmd, **kwargs):
        assert cmd[0].endswith('/gh'), cmd
        if cmd[1] == 'api':
            return 0, json.dumps([[note]])
        return 0, json.dumps({'state': 'OPEN'})

    config = {'default_repo': repo, 'pm_author': 'pm'}
    with patch.multiple(a, H=home, D=str(path.parent), run=gh_only,
                        load=lambda name, default: config if name == 'config.json' else default,
                        save=lambda *args: None, wake_asks=lambda: {}, quota_back=lambda *_: None,
                        finished_runs=lambda *_, **__: [], finished_procs=lambda *_: [], finished_cards=lambda *_: [],
                        resume_card=lambda t, reason: (calls.append((t['id'], reason)), (0, ''))[1]):
        a.pr_resume()
        assert {tid for tid, _ in calls} == {'dev', 'other-role', 'pm-open'}, calls
        assert all(url in reason for _, reason in calls), calls
        calls.clear()
        # A merge is still irrelevant to the PM hold. Ordinary waits keep their existing merged-PR wake.
        with patch.multiple(a, qa_change_rounds=lambda *_: [], pr_approved=lambda *_: (True, 'merged')):
            a.pr_resume()
        assert {tid for tid, _ in calls} == {'dev', 'other-role', 'pm-open'}, calls
print('PM no-go and dependent assessment stayed held; ordinary QA and merge wakes preserved')
