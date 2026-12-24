"""Exercise PR resume for historical and current explicit backlog PM-selection parks."""
import importlib.machinery
import importlib.util
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

source = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name('attention')
loader = importlib.machinery.SourceFileLoader('selection_attention', str(source))
spec = importlib.util.spec_from_loader(loader.name, loader)
a = importlib.util.module_from_spec(spec)
loader.exec_module(a)
repo = 'acme/app'
rows = [dict(id=str(i), who='team-dev', title='Follow-up', since=5, status='scheduled', reason=reason)
        for i, reason in enumerate((
            'Waiting on the PM (team) to explicitly select the parent the export page backlog item and resume this card. Reference: PR #1300.',
            'Waiting on Team PM to explicitly select the export page on issue #1428. Background: PR #1300.',
            'Waiting on Team PM to explicitly select the export page (follow-up from PR #1300). Wake only after PM records selection.',
            'Waiting for the independent QA verdict for PR #1300; PM selection was already recorded.',
        ))]
with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as home:
    hermes = Path(home) / '.hermes'
    hermes.mkdir()
    (hermes / 'kanban.db').touch()
    with sqlite3.connect(hermes / 'kanban.db') as db:
        db.executescript('create table task_comments(id, task_id, author, body, created_at);'
                         'create table task_events(id, task_id, kind, payload, created_at);')
    calls = []
    config = {'default_repo': repo}
    with patch.multiple(a, H=home, load=lambda name, default: config if name == 'config.json' else default,
                        save=lambda *args: None, kanban_waiting=lambda: rows, qa_change_rounds=lambda *args: [],
                        pr_approved=lambda *args: (True, 'approved in review'), merge_ready=lambda *args: (True, None),
                        resume_card=lambda t, reason: (calls.append(t['id']), (0, ''))[1]):
        a.pr_resume()
    assert calls == ['3'], calls
print('Explicit PM-selection stays parked; ordinary PR wait resumes')
