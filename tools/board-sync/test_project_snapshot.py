#!/usr/bin/env python3
"""Offline checks for one fresh read on concurrent project item-count changes."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest


TARGET = os.environ.get('BOARD_SYNC_TARGET') or Path(__file__).with_name('board-sync')
loader = importlib.machinery.SourceFileLoader('board_sync', str(TARGET))
spec = importlib.util.spec_from_loader(loader.name, loader)
sync = importlib.util.module_from_spec(spec)
loader.exec_module(sync)


def item(i, kind='DraftIssue'):
    content = {'__typename': kind}
    if kind == 'PullRequest':
        content.update(id='pr1', number=7, state='OPEN', merged=False, isDraft=True,
                       headRefOid='a' * 40, baseRefName='main', baseRefOid='b' * 40,
                       repository={'nameWithOwner': 'o/r'}, labels=connection(0),
                       closingIssuesReferences=connection(0))
    return {'id': i, 'isArchived': False, 'status': {'name': 'In Review'},
            'qaSha': None, 'qaEvidence': None, 'content': content}


def connection(count, *nodes, cursor=None):
    return {'totalCount': count, 'nodes': list(nodes),
            'pageInfo': {'hasNextPage': cursor is not None, 'endCursor': cursor}}


class ProjectSnapshot(unittest.TestCase):
    def run_sync(self, script, dry=False):
        calls, out, err = [], [], []
        replies = iter(script)

        def transport(args):
            self.assertTrue(sync.read_only(args), f'unexpected write: {args[:2]}')
            query = args[3]
            cursor = next((a[6:] for a in args[4:] if a.startswith('after=')), None)
            what = 'items' if query.startswith('query=query Items') else 'nested'
            calls.append((what, cursor))
            expected, data = next(replies)
            self.assertEqual(calls[-1], expected)
            if what == 'items':
                data = {'repositoryOwner': {'projectV2': {'id': 'P', 'items': data,
                        'field': {'id': 'F', 'options': [{'id': 'O', 'name': 'In Progress'}]}}}}
            return json.dumps({'data': data})

        with tempfile.TemporaryDirectory() as root:
            cfg = Path(root) / 'config.json'
            cfg.write_text(json.dumps({'owner': 'o', 'project': 1, 'repo': 'o/r',
                                       'qa_acceptances': str(Path(root) / 'absent.json')}))
            import contextlib
            import io
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                rc = sync.main(['--dry-run'] if dry else [], run=transport, cfg_path=cfg)
            out, err = stdout.getvalue().splitlines(), stderr.getvalue().splitlines()
        return rc, calls, out, err

    def test_changed_count_restarts_from_first_page_and_replans(self):
        start, more = ('items', None), ('items', 'old')
        script = [(start, connection(2, item('old1', 'PullRequest'), cursor='old')),
                  (more, connection(3, item('old2'))),
                  (start, connection(2, item('fresh1'), cursor='fresh')),
                  (('items', 'fresh'), connection(2, item('fresh2', 'PullRequest')))]
        rc, calls, out, err = self.run_sync(script, dry=True)
        self.assertEqual((rc, out), (0, ['would move PR o/r#7 (item fresh2): In Review -> In Progress']), err)
        self.assertEqual(calls, [k for k, _ in script])

    def test_persistent_change_aborts_before_writes(self):
        start = ('items', None)
        first = (start, connection(2, item('first'), cursor='a'))
        changed = (('items', 'a'), connection(3, item('next')))
        rc, calls, out, err = self.run_sync([first, changed, first, changed])
        self.assertEqual(rc, 1)
        self.assertEqual(calls, [first[0], changed[0]] * 2)
        self.assertFalse(out)
        self.assertIn('aborted before any mutation (fail closed): project items: totalCount changed between pages', err[-1])

    def test_missing_count_or_bad_page_is_not_retried(self):
        start = ('items', None)
        for count in (None, '2', False, -1):
            with self.subTest(count=count):
                initial = (start, connection(2, item('first'), cursor='a'))
                page = (('items', 'a'), connection(count, item('next')))
                rc, calls, out, err = self.run_sync([initial, page])
                self.assertEqual((rc, calls, out), (1, [initial[0], page[0]], []))
                self.assertIn('fail closed', err[0])
        for bad in (connection(2, item('only')), connection(2, item('same'), item('same'))):
            rc, calls, out, err = self.run_sync([(start, bad)])
            self.assertEqual((rc, calls, out), (1, [start], []))
            self.assertIn('fail closed', err[0])

    def test_nested_count_change_is_not_retried(self):
        node = item('one', 'PullRequest')
        node['content']['labels'] = connection(2, {'name': 'qa'}, cursor='labels')
        start = ('items', None)
        nested = ('nested', 'labels')
        rc, calls, out, err = self.run_sync([(start, connection(1, node)),
            (nested, {'node': {'labels': connection(3, {'name': 'qa-passed'})}})])
        self.assertEqual((rc, calls, out), (1, [start, nested], []))
        self.assertIn('labels: totalCount changed between pages', err[0])

    def test_fresh_view_during_prewrite_recheck_cancels_stale_move(self):
        start = ('items', None)
        original = item('one', 'PullRequest')  # planned move: In Review → In Progress
        already_done = dict(original, status={'name': 'In Progress'})
        script = [(start, connection(1, original)),
                  (start, connection(2, original, cursor='old')),
                  (('items', 'old'), connection(3, item('discard'))),
                  (start, connection(1, already_done))]
        rc, calls, out, err = self.run_sync(script)
        self.assertEqual((rc, calls, out), (0, [k for k, _ in script], []), err)
        self.assertIn('source, registry or target changed since plan', err[-1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
