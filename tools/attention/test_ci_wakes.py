#!/usr/bin/env python3
"""Exercise the PR watcher with terminal GitHub responses and no live writes."""
import contextlib
import io
import json
import os
from pathlib import Path
import runpy

import tempfile
import unittest
from unittest.mock import patch

TARGET = os.environ.get('ATTENTION_TARGET', str(Path(__file__).with_name('attention')))
NS = runpy.run_path(TARGET, run_name='attention_ci_wakes_test')
G = NS['pr_resume'].__globals__
REPO = 'example/team'
HEAD = 'a' * 40
OTHER_HEAD = 'b' * 40


class CheckWakes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        db = self.home / '.hermes/kanban.db'
        db.parent.mkdir()
        db.touch()
        self.state = {}
        self.views = {}
        self.recheck = {}
        self.jobs = {}
        self.wakes = []
        self.attempts = []
        self.outcome = 0
        self.approval = (False, 'waiting')
        self.reason = 'waiting on current hosted checks for PR #49'
        self.since = 2000000000
        fake = dict(H=str(self.home), load=self.load, save=self.save, newer_focus_hold=lambda *a: False,
                    kanban_waiting=self.waiting, quota_back=lambda _: None,
                    pr_approved=lambda *a: self.approval, implementer=lambda *a: None,
                    run=self.provider, resume_card=self.resume)
        p = patch.dict(G, fake)
        p.start()
        self.addCleanup(p.stop)

    def load(self, name, default):
        return {'default_repo': REPO} if name == 'config.json' else self.state.get(name, default)

    def save(self, name, data):
        self.state[name] = json.loads(json.dumps(data))

    def waiting(self):
        return [{'id': 'target', 'who': 'dev', 'title': '', 'since': self.since,
                 'reason': self.reason, 'status': 'scheduled'}]

    def provider(self, cmd, **kwargs):
        if cmd[1:3] == ['pr', 'view']:
            view = self.views.get(cmd[3])
            if view is None:
                return 1, ''
            if cmd[-1] == 'headRefOid,state':
                view = self.recheck.get(cmd[3], view)
            return 0, json.dumps(view)
        self.assertEqual(cmd[1], 'api')  # any unexpected operation fails the test
        self.assertTrue(cmd[2].startswith(f'repos/{REPO}/actions/jobs/'), cmd)
        job = self.jobs.get(int(cmd[2].split('/')[-1]))
        return (0, json.dumps(job)) if job else (1, '')

    def check(self, number, run, attempt, job, label='Test', conclusion='FAILURE', head=HEAD,
              completed='2026-11-29T19:08:46Z', status='COMPLETED', append=False):
        view = self.views.setdefault(number, {})
        checks = list(view.get('statusCheckRollup', [])) if append else []
        checks.append(dict(__typename='CheckRun', name=label, status=status, conclusion=conclusion,
                           detailsUrl=f'https://github.com/{REPO}/actions/runs/{run}/job/{job}', completedAt=completed))
        view.update(state='OPEN', headRefOid=head, statusCheckRollup=checks)
        self.jobs[job] = dict(id=job, run_id=run, run_attempt=attempt, head_sha=head,
                              status=status.lower(), conclusion=conclusion.lower(), completed_at=completed)

    def resume(self, task, why):
        self.attempts.append(why)
        if self.outcome == 0:
            self.wakes.append(why)
        return self.outcome, ''

    def tick(self):
        with contextlib.redirect_stdout(io.StringIO()):
            NS['pr_resume']()
        self.since += 60  # same task re-parks; watcher state round-trips through JSON

    def test_same_attempt_does_not_wake_again_when_pr_reference_set_shrinks_then_expands(self):
        self.check('49', 499, 1, 491)
        self.check('48', 488, 1, 481, head=OTHER_HEAD)
        self.reason += ' (PR #48 context)'
        self.tick()
        self.assertEqual(len(self.wakes), 1)
        self.reason = 'waiting on current hosted checks for PR #49'
        self.tick()
        self.reason += ' (PR #48 context)'
        self.tick()
        self.assertEqual(len(self.wakes), 1, self.wakes)

    def test_new_attempt_and_new_run_wake_even_with_same_terminal_summary(self):
        self.check('49', 499, 1, 491)
        self.tick()
        self.check('49', 499, 2, 492)
        self.tick()
        self.check('49', 500, 1, 501)
        self.tick()
        self.assertEqual(len(self.wakes), 3, self.wakes)

    def test_rollup_changes_for_already_consumed_attempt_do_not_create_a_new_wake(self):
        self.check('49', 499, 1, 491)
        self.tick()
        self.check('49', 499, 1, 492, label='Quality', append=True)
        self.tick()
        self.assertEqual(len(self.wakes), 1, self.wakes)
        self.assertEqual(len(self.state['pr-ci-resumed.json']['target']), 1)

    def test_new_head_wakes_and_queued_checks_do_not(self):
        self.check('49', 499, 1, 491)
        self.tick()
        self.check('49', 500, 1, 501, head=OTHER_HEAD, status='QUEUED', conclusion='')
        self.tick()
        self.assertEqual(len(self.wakes), 1)
        self.check('49', 500, 1, 501, head=OTHER_HEAD, conclusion='SUCCESS')
        self.tick()
        self.assertEqual(len(self.wakes), 2)
        self.assertIn('1 passed', self.wakes[-1])

    def test_existing_approval_does_not_mask_later_hosted_result(self):
        self.approval = (True, 'approved in review at aaaaaaa review-event:1')
        self.tick()
        self.check('49', 499, 1, 491)
        self.tick()
        self.tick()
        self.assertEqual(len(self.wakes), 2, self.wakes)
        self.assertIn('hosted checks finished', self.wakes[-1])
        self.approval = (True, 'approved in review at aaaaaaa review-event:2')
        self.tick()
        self.assertEqual(len(self.wakes), 3, self.wakes)

    def test_failed_local_resume_does_not_consume_result(self):
        self.check('49', 499, 1, 491)
        self.outcome = 1
        self.tick()
        self.outcome = 0
        self.tick()
        self.assertEqual(len(self.attempts), 2)
        self.assertEqual(len(self.wakes), 1)

    def test_incomplete_evidence_or_head_race_cannot_wake(self):
        self.check('49', 499, 1, 491)
        for field, invalid in [('head_sha', OTHER_HEAD), ('run_attempt', None), ('status', 'in_progress'),
                               ('run_id', 500), ('id', 492), ('conclusion', 'success')]:
            with self.subTest(field=field):
                old = self.jobs[491][field]
                self.jobs[491][field] = invalid
                self.tick()
                self.assertEqual(self.wakes, [])
                self.jobs[491][field] = old
        self.recheck['49'] = {'state': 'OPEN', 'headRefOid': OTHER_HEAD}
        self.tick()
        self.assertEqual(self.wakes, [])
        self.recheck.clear()
        self.tick()
        self.assertEqual(len(self.wakes), 1)

    def test_other_status_provider_preserves_pending_and_success(self):
        self.views['49'] = dict(state='OPEN', headRefOid=HEAD, statusCheckRollup=[{
            '__typename': 'StatusContext', 'context': 'External CI', 'state': 'PENDING',
            'targetUrl': 'https://checks.example/test'}])
        self.tick()
        self.assertEqual(self.wakes, [])
        self.views['49']['statusCheckRollup'][0]['state'] = 'SUCCESS'
        self.tick()
        self.tick()
        self.assertEqual(len(self.wakes), 1)

    def proof_only(self, **overrides):
        check = {
            '__typename': 'CheckRun', 'name': 'Proof', 'workflowName': '',
            'status': 'COMPLETED', 'conclusion': 'SKIPPED',
            'detailsUrl': 'https://dashboardbackend.blacksmith.sh/track/run-proof?pr_number=49&ref=codesmith_check',
            'startedAt': '2026-12-02T18:09:05Z', 'completedAt': '2026-12-02T18:09:04Z',
        }
        check.update(overrides)
        self.views['49'] = dict(state='OPEN', headRefOid=HEAD, statusCheckRollup=[check])

    def test_skipped_blacksmith_proof_alone_is_not_hosted_ci(self):
        self.proof_only()
        self.tick()
        self.assertEqual(self.attempts, [])
        self.assertNotIn('pr-ci-resumed.json', self.state)
        self.assertFalse(self.state.get('state.json', {}).get('pr_resumed'))

    def test_genuine_hosted_completion_after_skipped_proof_wakes_once(self):
        self.proof_only()
        self.tick()
        self.check('49', 499, 1, 491, conclusion='SUCCESS', append=True)
        self.tick()
        self.tick()
        self.assertEqual(len(self.wakes), 1, self.wakes)
        self.assertIn('1 passed', self.wakes[0])

    def test_late_skipped_proof_does_not_rewake_a_completed_attempt(self):
        self.proof_only()
        proof = self.views['49']['statusCheckRollup'][0]
        self.check('49', 499, 1, 491, conclusion='SUCCESS')
        self.tick()
        self.views['49']['statusCheckRollup'].append(proof)
        self.tick()
        self.assertEqual(len(self.wakes), 1, self.wakes)
        self.assertEqual(len(self.state['pr-ci-resumed.json']['target']), 1)

    def test_other_lone_terminal_checks_retain_existing_semantics(self):
        for override, summary in (
            ({'conclusion': 'SUCCESS'}, '1 passed'),
            ({'conclusion': 'FAILURE'}, 'FAILED Proof'),
            ({'detailsUrl': 'https://dashboardbackend.blacksmith.sh.example/track/run-proof?ref=codesmith_check'}, '0 passed'),
            ({'workflowName': 'Secret scan'}, '0 passed'),
            ({'name': 'Another check'}, '0 passed'),
        ):
            with self.subTest(override=override):
                self.state.clear()
                self.wakes.clear()
                self.proof_only(**override)
                self.tick()
                self.assertEqual(len(self.wakes), 1, self.wakes)
                self.assertIn(summary, self.wakes[0])

    def test_draft_pr_with_only_skipped_checks_does_not_wake(self):
        self.proof_only(name='Another check')
        self.views['49']['isDraft'] = True
        self.tick()
        self.assertEqual(self.wakes, [])
        self.views['49']['isDraft'] = False  # the same rollup on a ready PR still wakes (docs-only PRs)
        self.tick()
        self.assertEqual(len(self.wakes), 1, self.wakes)

    def test_legacy_last_wake_does_not_replay_but_new_same_summary_runs_survive(self):
        self.check('49', 499, 1, 491)
        old = f'{REPO}#49 hosted checks finished at aaaaaaa: FAILED Test'
        self.state['state.json'] = {'pr_resumed_why': {'target': old}, 'pr_resumed': {'target': 1795979616}}
        self.tick()
        self.assertEqual(self.wakes, [])
        self.check('49', 500, 1, 501, completed='2026-11-29T19:22:00Z')
        self.tick()
        self.assertEqual(len(self.wakes), 1, self.wakes)


if __name__ == '__main__':
    unittest.main()
