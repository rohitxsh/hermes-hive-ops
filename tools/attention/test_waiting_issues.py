"""Regression coverage for GitHub issues in the scoped waiting-on-me list."""
import contextlib
import io
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

WAITING = runpy.run_path(str(Path(__file__).with_name('attention')))['waiting']
G = WAITING.__globals__
REPO = 'example/alpha-team'
CONFIG = {'github_owner': 'owner', 'waiting_issue_repos': {'alpha-team': REPO}}


class WaitingIssues(unittest.TestCase):
    def output(self, profile, response, show_all=False):
        out = io.StringIO()
        with patch.dict(G, {
            'caller_profile': lambda: profile,
            'kanban_waiting': lambda: [],
            'approvals_waiting': lambda: [],
            'open_decisions': lambda: [],
            'load': lambda name, default: CONFIG if name == 'config.json' else default,
        }), patch.dict(G) as g, contextlib.redirect_stdout(out):
            calls = []

            def run(cmd, **kwargs):
                calls.append(cmd)
                return response

            g['run'] = run
            WAITING(show_all)
        return out.getvalue(), calls

    def test_lists_assigned_issues_from_all_pages_but_not_pull_requests(self):
        pages = [[{'number': 4, 'title': 'Prepare release', 'labels': []},
                  {'number': 7, 'title': 'Implement change', 'pull_request': {}}],
                 [{'number': 3, 'title': 'Repository settings', 'labels': [{'name': 'needs-owner-review'}]}]]
        out, calls = self.output('alpha-team', (0, json.dumps(pages)))
        self.assertIn('https://github.com/example/alpha-team/issues/3', out)
        self.assertIn('needs-owner-review', out)
        self.assertIn('https://github.com/example/alpha-team/issues/4', out)
        self.assertNotIn('Implement change', out)
        self.assertEqual(len(calls), 1)
        self.assertIn('--paginate', calls[0])
        self.assertIn('repos/example/alpha-team/issues?state=open&assignee=owner&per_page=100', calls[0])

    def test_unrelated_profile_does_not_query_other_repos(self):
        out, calls = self.output('beta-team', (0, '[]'))
        self.assertEqual(calls, [])
        self.assertEqual(out, 'Nothing is waiting on you.\n')

    def test_api_failure_is_not_an_empty_list(self):
        out, calls = self.output('alpha-team', (1, ''))
        self.assertIn(f'Could not check assigned GitHub issues in {REPO}', out)
        self.assertNotIn('Nothing is waiting on you.', out)
        self.assertEqual(len(calls), 1)

    def test_all_includes_configured_repos(self):
        _, calls = self.output('beta-team', (0, '[[]]'), show_all=True)
        self.assertEqual(len(calls), 1)


if __name__ == '__main__':
    unittest.main()
