#!/usr/bin/env python3
"""Exercise the PR watcher with terminal GitHub responses and no live writes."""
import contextlib
import io
import json
import os
from pathlib import Path
import runpy

import tempfile
import time
import unittest
from unittest.mock import patch

TARGET = os.environ.get('ATTENTION_TARGET', str(Path(__file__).with_name('attention')))
NS = runpy.run_path(TARGET, run_name='attention_ci_wakes_test')
G = NS['pr_resume'].__globals__
PR_APPROVED = G['pr_approved']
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
        self.woken = []
        self.reassigns = []
        self.diffs = {}
        self.passed = None
        self.holder = 'dev'
        self.fetches = 0
        self.attempt_runs = {}
        self.outcome = 0
        self.approval = (False, 'waiting')
        self.reason = 'waiting on current hosted checks for PR #49'
        self.since = 2000000000
        fake = dict(H=str(self.home), load=self.load, save=self.save, newer_focus_hold=lambda *a: False,
                    kanban_waiting=self.waiting, quota_back=lambda _: None,
                    pr_approved=lambda *a: self.approval, implementer=lambda *a: 'dev' if self.passed else None,
                    qa_passed_head=lambda *a: self.passed, run=self.provider, resume_card=self.resume)
        p = patch.dict(G, fake)
        p.start()
        self.addCleanup(p.stop)

    rounds = ()

    def load(self, name, default):
        return {'default_repo': REPO} if name == 'config.json' else self.state.get(name, default)

    def save(self, name, data):
        self.state[name] = json.loads(json.dumps(data))

    def waiting(self):
        return [{'id': 'target', 'who': self.holder, 'title': '', 'since': self.since,
                 'reason': self.reason, 'status': 'scheduled'}]

    def provider(self, cmd, **kwargs):
        if cmd[1:3] == ['pr', 'view']:
            self.fetches += cmd[-1] != 'headRefOid,state'
            view = self.views.get(cmd[3])
            if view is None:
                return 1, ''
            if cmd[-1] == 'headRefOid,state':
                view = self.recheck.get(cmd[3], view)
            return 0, json.dumps(view)
        if cmd[1:3] == ['kanban', 'reassign']:
            self.reassigns.append(cmd[3:])
            return 0, ''
        if cmd[1] == 'api' and cmd[-1].endswith('/reviews?per_page=100'):
            return 0, '[[]]'
        if cmd[1] == 'api' and cmd[-1].startswith(f'repos/{REPO}/issues/') and '/comments?' in cmd[-1]:
            return 0, json.dumps([self.rounds])
        if cmd[2].startswith(f'repos/{REPO}/actions/runs/'):
            run, _, attempt = cmd[2].split('/')[-3:]
            record = self.attempt_runs.get((int(run), int(attempt)))
            return (0, json.dumps(record)) if record else (1, '')
        if '/compare/' in cmd[-1]:
            diff = self.diffs.get(cmd[-1].rsplit('...', 1)[1])
            return (0, diff) if diff else (1, '')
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
        view.update(state='OPEN', headRefOid=head, baseRefName='main', statusCheckRollup=checks)
        self.jobs[job] = dict(id=job, run_id=run, run_attempt=attempt, head_sha=head,
                              status=status.lower(), conclusion=conclusion.lower(), completed_at=completed)

    def resume(self, task, why):
        self.attempts.append(why)
        if self.outcome == 0:
            self.wakes.append(why)
            self.woken.append(task['who'])
        return self.outcome, ''

    def tick(self):
        with contextlib.redirect_stdout(io.StringIO()):
            NS['pr_resume']()
        self.since += 60  # same task re-parks; watcher state round-trips through JSON

    def test_explicit_primary_run_ignores_unnamed_failure_until_primary_finishes(self):
        folder = self.home / '.local/state/claude-runs'
        folder.mkdir(parents=True)
        primary = folder / 'outcome-r13.status'
        primary.write_text('RUNNING')
        side = folder / 'auxiliary-probe.status'
        side.write_text('DONE 1')
        os.utime(side, (self.since + 1, self.since + 1))
        (folder / 'auxiliary-probe.spec').write_text(json.dumps({'cwd': '/scratch/workspaces/target'}))
        self.reason = 'Waiting for ~/.local/state/claude-runs/outcome-r13.status to finish the whole outcome.'
        self.tick()
        self.assertEqual(self.attempts, [])
        primary.write_text('DONE 1')
        os.utime(primary, (self.since + 1, self.since + 1))
        self.tick()
        self.assertEqual(len(self.attempts), 1)
        self.assertIn('outcome-r13 (DONE)', self.attempts[0])

    def test_unnamed_failure_still_wakes_without_an_explicit_primary_run(self):
        folder = self.home / '.local/state/claude-runs'
        folder.mkdir(parents=True)
        side = folder / 'release-check.status'
        side.write_text('DONE 1')
        os.utime(side, (self.since + 1, self.since + 1))
        (folder / 'release-check.spec').write_text(json.dumps({'cwd': '/scratch/workspaces/target'}))
        self.reason = 'Waiting for the independent QA and hosted results.'
        self.tick()
        self.assertEqual(len(self.attempts), 1)
        self.assertIn('release-check (failed, exit 1)', self.attempts[0])

    def test_explicit_automatic_actions_check_wait_wakes_after_both_runs_finish(self):
        self.reason = ('Waiting for the automatic GitHub Actions checks for PR #49: '
                       'App tests 123456789 and secret scan 123456790. On hosted completion verify runner time.')
        self.check('49', 123456789, 1, 491, conclusion='SUCCESS')
        self.check('49', 123456790, 1, 492, label='Secret scan', conclusion='SUCCESS', status='IN_PROGRESS', append=True)
        self.tick()
        self.assertEqual(self.attempts, [])
        self.views['49']['statusCheckRollup'][-1]['status'] = 'COMPLETED'
        self.jobs[492]['status'] = 'completed'
        self.tick()
        self.assertEqual(len(self.wakes), 1)
        self.assertIn('2 passed', self.wakes[0])
        self.tick()
        self.assertEqual(len(self.attempts), 1)

    def test_automatic_actions_check_context_and_approval_wait_do_not_wake(self):
        self.check('49', 123456789, 1, 491, conclusion='SUCCESS')
        self.reason = 'Waiting for the artifact; automatic GitHub Actions checks for PR #49 are background context.'
        self.tick()
        self.reason = 'Waiting for the automatic GitHub Actions checks for PR #49 and human approval.'
        self.tick()
        self.assertEqual(self.attempts, [])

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

    def test_card_named_first_holds_back_green_checks_until_it_closes(self):
        import sqlite3
        card = G['card_first']
        db = sqlite3.connect(':memory:')
        db.execute('create table tasks(id, status)')
        db.executemany('insert into tasks values(?, ?)', [('t_aaaa1111', 'scheduled'), ('t_bbbb2222', 'done')])
        t = {'id': 't_cccc3333', 'who': 'team-dev', 'reason': 'Waiting for t_aaaa1111 to finish QA and hosted checks for PR #49. Then merge.'}
        self.assertTrue(card(db, t))
        self.assertFalse(card(db, dict(t, who='team-qa')))
        self.assertFalse(card(db, dict(t, reason=t['reason'].replace('aaaa1111', 'bbbb2222'))))
        self.assertFalse(card(db, dict(t, reason='Waiting for hosted checks for PR #49. Then hand over to t_aaaa1111.')))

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

    def qa_passed_then_refreshed(self, own_change=False, conclusion='SUCCESS'):
        """QA passed at HEAD (card with QA, Dev implemented); the PR is now at OTHER_HEAD with finished checks."""
        self.passed, self.holder = HEAD, 'qa'
        self.diffs[HEAD] = 'diff --git a/x b/x\nindex 1111..2222 100644\n@@ -1,2 +1,2 @@ f\n a\n-b\n+c\n'
        self.diffs[OTHER_HEAD] = ('diff --git a/x b/x\nindex 3333..4444 100644\n@@ -40,2 +40,2 @@ f\n a\n-b\n+'
                                  + ('d' if own_change else 'c') + '\n')
        self.check('49', 500, 1, 501, head=OTHER_HEAD, conclusion=conclusion)

    def test_base_only_update_carries_qa_and_hands_green_checks_to_implementer_once(self):
        self.qa_passed_then_refreshed()
        self.tick()
        self.tick()  # same attempt on a later tick: no second note
        self.assertEqual(self.reassigns, [['target', 'dev']])
        self.assertEqual(self.woken, ['dev'], self.wakes)
        self.assertIn('QA carries to bbbbbbbb: only main changed since the QA pass at aaaaaaaa', self.wakes[0])
        self.assertIn('1 passed', self.wakes[0])
        self.assertNotIn('step that waited', self.wakes[0])

    def test_own_diff_change_failure_or_unreadable_diff_wakes_as_before(self):
        for case in ('own change', 'failure', 'unreadable'):
            with self.subTest(case=case):
                self.state.clear()
                self.wakes.clear()
                self.woken.clear()
                self.qa_passed_then_refreshed(own_change=case == 'own change',
                                              conclusion='FAILURE' if case == 'failure' else 'SUCCESS')
                if case == 'unreadable':
                    del self.diffs[OTHER_HEAD]
                self.tick()
                self.assertEqual(self.reassigns, [])
                self.assertEqual(self.woken, ['qa'])
                self.assertEqual(len(self.wakes), 1, self.wakes)
                self.assertNotIn('QA carries', self.wakes[0])
                self.assertIn('step that waited for these checks', self.wakes[0])

    def test_marking_ready_does_not_make_old_skipped_actions_a_completion(self):
        self.holder = 'team-qa'
        self.reason = 'Waiting for the automatic GitHub Actions checks for PR #49'
        self.check('49', 499, 1, 491, conclusion='SKIPPED')
        self.check('49', 500, 1, 492, label='Secret scan', conclusion='SKIPPED', append=True)
        self.views['49']['statusCheckRollup'].append(dict(
            __typename='CheckRun', name='Proof', workflowName='', status='COMPLETED',
            conclusion='SKIPPED', detailsUrl=f'https://github.com/{REPO}/pull/49/checks'))
        for run in (499, 500):
            self.attempt_runs[run, 1] = dict(id=run, run_attempt=1, head_sha=HEAD,
                                            status='completed', conclusion='skipped')
        self.views['49']['isDraft'] = True
        self.tick()
        self.views['49']['isDraft'] = False
        self.tick()
        self.assertEqual(self.attempts, [])
        self.assertNotIn('pr-ci-resumed.json', self.state)
        self.check('49', 501, 1, 493, head=OTHER_HEAD, conclusion='SUCCESS')
        self.tick()
        self.tick()
        self.assertEqual(len(self.wakes), 1)
        self.assertIn('1 passed', self.wakes[0])

    def test_zero_pass_actions_needs_a_verified_non_skipped_attempt(self):
        self.check('49', 499, 2, 491, conclusion='SKIPPED')
        self.views['49']['isDraft'] = False
        record = dict(id=499, run_attempt=2, head_sha=HEAD, status='completed', conclusion='success')
        self.tick()  # missing response
        for field, invalid in [('head_sha', OTHER_HEAD), ('run_attempt', 1), ('id', 500),
                               ('status', 'in_progress'), ('conclusion', None)]:
            self.attempt_runs[499, 2] = dict(record, **{field: invalid})
            self.tick()
        self.assertEqual(self.attempts, [])
        self.attempt_runs[499, 2] = record
        self.tick()
        self.tick()
        self.assertEqual(len(self.wakes), 1)
        self.assertIn('0 passed', self.wakes[0])
        self.check('49', 500, 1, 492, conclusion='SKIPPED', append=True)
        self.attempt_runs[500, 1] = dict(record, id=500, run_attempt=1, conclusion='skipped')
        self.tick()
        self.assertEqual(len(self.wakes), 1, 'a late skipped suite is not new completion evidence')

    def test_cancelled_workflow_with_skipped_jobs_is_reported_as_failed(self):
        self.check('49', 499, 1, 491, conclusion='SKIPPED')
        self.attempt_runs[499, 1] = dict(id=499, run_attempt=1, head_sha=HEAD,
                                        status='completed', conclusion='cancelled')
        self.tick()
        self.assertEqual(len(self.wakes), 1)
        self.assertIn('FAILED run 499 (cancelled)', self.wakes[0])

    def mergeable(self, number='49', head=HEAD, run=499, job=491, **overrides):
        """PR approved by a person, every check green, GitHub mergeStateStatus CLEAN."""
        self.check(number, run, 1, job, conclusion='SUCCESS', head=head)
        self.views[number].update(isDraft=False, reviewDecision='APPROVED', mergeStateStatus='CLEAN',
                                  latestReviews=[{'author': {'login': 'person'}, 'authorAssociation': 'MEMBER', 'state': 'APPROVED'}])
        self.views[number].update(overrides)

    # A park that names its checks by number only, so no CI wait pattern matches it
    UNMATCHED = ('Waiting for both ordinary GitHub Actions runs for PR #49 on ' + HEAD + ': App PR checks '
                 '1000000457 and Secret scan 1000000404. QA and approval carry because the patch is unchanged.')

    def test_mergeable_pr_wakes_unmatched_wording_once_per_head(self):
        self.reason, self.since = self.UNMATCHED, time.time() - 3600
        self.assertIsNone(G['CI_WAIT'].search(self.reason))
        self.mergeable()
        self.tick()
        self.tick()  # the card re-parked on the same head: no second wake
        self.assertEqual(len(self.wakes), 1, self.wakes)
        self.assertIn(f'{REPO}#49 is approved, every check passed', self.wakes[0])
        self.assertIn('mergeable (CLEAN) at aaaaaaa', self.wakes[0])
        self.mergeable(head=OTHER_HEAD, run=500, job=501)
        self.tick()
        self.tick()
        self.assertEqual(len(self.wakes), 2, self.wakes)
        self.assertIn('at bbbbbbb', self.wakes[1])

    def test_mergeable_fallback_needs_green_checks_approval_clean_and_one_open_pr(self):
        cases = {
            'pending check': dict(status='IN_PROGRESS', conclusion=''),   # beside a green one
            'failing check': dict(conclusion='FAILURE'),
            'no approval': dict(reviewDecision='REVIEW_REQUIRED', latestReviews=[]),
            'agent-only approval': dict(latestReviews=[{'author': {'login': 'Agents'}, 'authorAssociation': 'MEMBER', 'state': 'APPROVED'}]),
            'approval by a stranger': dict(latestReviews=[{'author': {'login': 'person'}, 'authorAssociation': 'NONE', 'state': 'APPROVED'}]),
            'dismissed approval': dict(latestReviews=[{'author': {'login': 'person'}, 'authorAssociation': 'MEMBER', 'state': 'DISMISSED'}]),
            'not clean': dict(mergeStateStatus='BLOCKED'),
            'draft': dict(isDraft=True),
            'second open PR': {},
        }
        for case, change in cases.items():
            with self.subTest(case=case):
                self.state.clear()
                self.views.clear()
                self.attempts.clear()
                self.reason, self.since = self.UNMATCHED, time.time() - 3600
                self.mergeable()
                check = {k: change.pop(k) for k in ('status', 'conclusion') if k in change}
                if check:
                    rollup = self.views['49']['statusCheckRollup']
                    rollup.append(dict(rollup[0], name='Second', **check))
                self.views['49'].update(change)
                if case == 'second open PR':
                    self.reason += ' PR #48 follows.'
                    self.mergeable('48', run=480, job=481)  # two ready PRs: which one the card waits on is unclear
                with patch.dict(G, load=lambda n, d: {'default_repo': REPO, 'agent_github_logins': ['agents']}
                                if n == 'config.json' else self.state.get(n, d)):
                    self.tick()
                self.assertEqual(self.attempts, [])

    def test_fallback_waits_ten_minutes_after_the_park(self):
        self.reason, self.since = self.UNMATCHED, time.time() - 300
        self.mergeable()
        self.tick()
        self.assertEqual((self.attempts, self.fetches), ([], 0))
        self.since = time.time() - 660
        self.tick()
        self.assertEqual(len(self.wakes), 1, self.wakes)

    def test_wait_for_someone_elses_merge_skips_the_fallback(self):
        # a card waiting on another lane's PR (5 Dec) was woken while that PR was merely CLEAN, only to re-park
        self.reason = ('Waiting for PR #49 to merge in the existing DevOps lane, then for hosted verification that the '
                       'guard rejects the old file. GitHub review 1000000001 approved head; PR remains open.')
        self.since = time.time() - 3600
        self.mergeable()
        self.tick()
        self.assertEqual((self.attempts, self.fetches), ([], 0))

    def test_two_cards_naming_one_pr_cost_one_fetch(self):
        self.since = time.time() - 3600
        self.mergeable()
        cards = [{'id': i, 'who': 'dev', 'title': '', 'since': self.since, 'reason': self.UNMATCHED, 'status': 'scheduled'}
                 for i in ('first', 'second')]
        with patch.dict(G, kanban_waiting=lambda: cards):
            self.tick()
        self.assertEqual(self.fetches, 1)
        self.assertEqual(len(self.wakes), 2, self.wakes)

    def test_fallback_reuses_the_view_pr_approved_read(self):
        self.reason, self.since = self.UNMATCHED, time.time() - 3600
        self.mergeable()
        with patch.dict(G, pr_approved=PR_APPROVED):
            self.tick()
        self.assertEqual(self.fetches, 1)   # pr_approved's own view; merge_ready read it from PR_VIEWS
        self.assertEqual(len(self.wakes), 1, self.wakes)

    def test_approval_carry_wording_is_not_an_approval_wait(self):
        # A park whose approval carries: its approval wake was used; green checks must still wake it
        self.reason = ('Waiting on PR #49 hosted app PR tests (run 1000000185) to finish on refreshed head ' + HEAD
                       + '. Build and secret scan passed; independent QA and human approval carry from the unchanged '
                       'patch. Merge only once required checks are green.')
        self.approval = (True, 'approved in review review-event:1000000003 at aaaaaaa qa-passed')
        self.state['state.json'] = {'pr_resumed_why': {'target': self.approval[1]}}
        self.check('49', 499, 1, 491, conclusion='SUCCESS')
        self.tick()
        self.tick()
        self.assertEqual(len(self.wakes), 1, self.wakes)
        self.assertIn('hosted checks finished at aaaaaaa: 1 passed', self.wakes[0])

    def test_one_review_wakes_once_across_heads(self):
        self.reason = 'Waiting for human approval on PR #49'
        self.approval = (True, 'approved in review review-event:1000000002 at aaaaaaa qa-passed')
        self.tick()
        self.approval = (True, 'approved in review review-event:1000000002 at bbbbbbb qa-passed')  # review moved to the new head
        self.tick()
        self.state['state.json']['pr_resumed_why']['target'] = 'until 2026-12-05T10:00'  # another wake overwrote it
        self.approval = (True, 'approved in review review-event:1000000002 at ccccccc qa-passed')
        self.tick()
        self.assertEqual(len(self.wakes), 1, self.wakes)
        self.approval = (True, 'approved in review review-event:1000000002,6200000000 at ccccccc qa-passed')  # a new review
        self.tick()
        self.assertEqual(len(self.wakes), 2, self.wakes)

    def qa_round(self, body, cid='IC_1', when='2034-01-01T00:00:00Z'):
        """A QA verdict comment on PR #49, which the waiting card names in its park reason."""
        self.reason = 'Resume on QA feedback for PR #49'
        if not hasattr(self, 'owner'):  # the waiting card's assignee posted the PR URL on it
            self.owner = True
            p = patch.dict(G, owns_pr=lambda *a: self.owner)
            p.start()
            self.addCleanup(p.stop)
        self.views.setdefault('49', {'state': 'OPEN'})
        self.rounds = [*self.rounds]
        self.rounds.append({'node_id': cid, 'author_association': 'COLLABORATOR', 'html_url': f'https://github.com/{REPO}/pull/49#issuecomment-{cid}',
                            'created_at': when, 'updated_at': when, 'body': body})

    def test_qa_changes_requested_round_wakes_implementer_once(self):
        self.qa_round('### QA round 1 — changes requested\n\nThe dialog buttons are too small.')
        self.tick()
        self.tick()  # same comment on a later tick (the card re-parked): no second wake
        self.assertEqual(self.woken, ['dev'], self.wakes)
        self.assertIn(f'https://github.com/{REPO}/pull/49#issuecomment-IC_1', self.wakes[0])
        self.qa_round('**QA round 2 — changes needed.** One gap remains.', cid='IC_2')
        self.tick()
        self.assertEqual(len(self.wakes), 2, self.wakes)
        self.assertIn('IC_2', self.wakes[1])
        self.rounds[1]['updated_at'] = '2099-01-02T00:00:00Z'  # a fresh edit to the latest verdict wakes too
        self.tick()
        self.assertEqual(len(self.wakes), 3, self.wakes)

    def test_qa_pass_round_older_round_and_qa_card_do_not_wake(self):
        self.qa_round('## QA round 2 — passed\n\nThe changes requested in round 1 are fixed.')
        self.qa_round('### QA round 1 — changes requested', cid='IC_0', when='2026-01-01T00:00:00Z')  # before the park
        self.tick()
        self.assertEqual(self.attempts, [])
        self.qa_round('### QA round 3 — changes requested', cid='IC_3')
        self.owner = False  # a card that only names the PR (waits for it to merge) is not its implementer
        self.tick()
        self.assertEqual(self.attempts, [])
        self.owner, self.holder = True, 'qa'  # QA's own card: its verdict is not news to it
        self.tick()
        self.assertEqual(self.attempts, [])

    def test_current_qa_pass_suppresses_old_round_even_if_old_comment_is_edited(self):
        self.qa_round('QA round 3 — changes requested', cid='old')
        self.qa_round(f'QA round 4: passed (PR #49 at `{HEAD}`)', cid='pass', when='2034-01-02T00:00:00Z')
        self.views['49']['headRefOid'] = HEAD
        self.rounds[0]['updated_at'] = '2034-01-03T00:00:00Z'
        self.since = int(G['dt'].datetime.fromisoformat('2034-01-02T12:00:00+00:00').timestamp())
        self.tick()
        self.assertEqual(self.attempts, [])

    def test_qa_changes_for_previous_head_do_not_wake_current_head(self):
        self.qa_round(f'QA round 3 — changes requested (PR #49 at `{OTHER_HEAD[:7]}`)', cid='stale')
        self.views['49']['headRefOid'] = HEAD
        self.tick()
        self.assertEqual(self.attempts, [])
        self.qa_round(f'QA round 4 — changes requested (PR #49 at `{HEAD}`)', cid='current')
        self.tick()
        self.assertEqual(len(self.wakes), 1, self.wakes)
        self.assertIn('#issuecomment-current', self.wakes[0])

    def test_merge_dependency_is_not_woken_by_qa_even_with_pr_url_in_history(self):
        self.qa_round('QA round 3 — changes requested')
        with self.cards(('dependency', 'dep', 'Waiting for PR #49 to merge (QA pending).'),
                        ('implementer', 'dev', 'Waiting for independent source QA on draft PR #49.')):
            self.tick()
        self.assertEqual(self.woken, ['dev'], self.wakes)

    def test_failed_qa_round_wake_retries(self):
        self.qa_round('### QA round 1 — changes requested')
        self.outcome = 1
        self.tick()
        self.outcome = 0
        self.tick()
        self.tick()
        self.assertEqual((len(self.attempts), len(self.wakes)), (2, 1))

    def cards(self, *specs):
        """Waiting cards (id, assignee, reason) that all name PR #49."""
        return patch.dict(G, kanban_waiting=lambda: [{'id': i, 'who': who, 'title': '', 'since': self.since,
                                                      'reason': reason, 'status': 'scheduled'} for i, who, reason in specs])

    def test_approval_wakes_only_the_card_that_carries_the_pr(self):
        # 5 Dec: one approval woke the PR's own card, a card waiting for that PR to merge and QA's card
        specs = (('owner', 'dev', 'Waiting for human approval on PR #49, then merge'),
                 ('later', 'ops', 'Waiting for PR #49 to merge, then release'),
                 ('other', 'ops', 'Release notes wait for human approval of PR #49'),
                 ('qa-card', 'qa', 'QA passed; waiting for a human approval of PR #49'))
        self.approval = (True, 'approved in review review-event:1 at aaaaaaa qa-passed')
        owners = {'owner'}
        with self.cards(*specs), patch.dict(G, owns_pr=lambda conn, tid, *a: tid in owners):
            self.tick()
            self.assertEqual(self.woken, ['dev'], self.wakes)
            # no card carries the PR: the naming cards wake as before, minus the merge wait and QA's own card
            self.state.clear()
            self.woken.clear()
            owners.clear()
            self.tick()
            self.assertEqual(sorted(self.woken), ['dev', 'ops'], self.wakes)
            self.state.clear()
            self.woken.clear()
            self.approval = (True, 'merged at aaaaaaa')   # a merge still wakes every card that names the PR
            self.tick()
            self.assertEqual(sorted(self.woken), ['dev', 'ops', 'ops', 'qa'], self.wakes)

    def test_qa_card_still_wakes_when_it_is_the_only_one_waiting(self):
        self.reason, self.holder = 'QA passed; waiting for a human approval of PR #49', 'qa'
        self.approval = (True, 'approved in review review-event:1 at aaaaaaa qa-passed')
        self.tick()
        self.assertEqual(self.woken, ['qa'], self.wakes)

    def test_handoff_events_mark_the_card_that_carries_the_pr(self):
        import sqlite3
        db = sqlite3.connect(self.home / '.hermes/kanban.db')
        db.executescript("create table tasks(id, status, assignee); create table task_events(task_id, kind, payload);"
                         "create table task_comments(task_id, author, body);"
                         "insert into tasks values ('impl', 'scheduled', 'dev'), ('dep', 'scheduled', 'dev'), ('qa', 'done', 'qa');")
        db.execute("insert into task_events values ('impl', 'review_requested', ?)",
                   (json.dumps({'summary': 'PR #49 ready at aaaaaaaa', 'implementer': 'dev'}),))
        db.execute("insert into task_events values ('dep', 'blocked', ?)", (json.dumps({'reason': 'needs PR #49 first'}),))
        db.execute("insert into task_events values ('dep', 'changes_requested', ?)", (json.dumps({'reason': 'see PR #490'}),))
        db.execute("insert into task_events values ('qa', 'changes_requested', ?)", (json.dumps({'reason': 'QA round 1 on PR #49'}),))
        db.commit()
        db.close()
        conn = sqlite3.connect(self.home / '.hermes/kanban.db')
        self.addCleanup(conn.close)
        G['HANDOFFS'].clear()
        self.assertEqual(G['handoff_cards'](conn, REPO, '49', REPO), {'impl': 'scheduled'})   # done cards don't count
        self.assertTrue(G['owns_pr'](conn, 'impl', 'dev', REPO, '49', REPO))
        self.assertFalse(G['owns_pr'](conn, 'dep', 'dev', REPO, '49', REPO))
        G['HANDOFFS'].clear()
        self.assertEqual(G['handoff_cards'](conn, 'other/repo', '49', REPO), {})   # "PR #N" means the default repo
        G['HANDOFFS'].clear()
        # ... or the card's own project's: a second project on the board has its own PR #49
        with patch.dict(G, load=lambda n, d: {'waiting_issue_repos': {'dev': 'other/repo'}} if n == 'config.json' else d):
            self.assertEqual(G['card_repo']('dev', REPO), 'other/repo')
            self.assertEqual(G['card_repo']('trial-dev', REPO), REPO)
            self.assertEqual(G['handoff_cards'](conn, 'other/repo', '49', REPO), {'impl': 'scheduled'})
            G['HANDOFFS'].clear()
            self.assertEqual(G['handoff_cards'](conn, REPO, '49', REPO), {})

    def test_approval_during_pending_checks_waits_for_them_then_wakes_once(self):
        # 5 Dec: approval wakes while checks ran re-parked on "Waiting for the automatic GitHub Actions checks"
        self.reason = 'Waiting for the automatic GitHub Actions checks for PR #49 and human approval.'
        self.approval = (True, 'approved in review review-event:1 at aaaaaaa qa-passed')
        self.check('49', 499, 1, 491, conclusion='', status='IN_PROGRESS')
        view = lambda slug, num, *a: (G['PR_VIEWS'].__setitem__(f'{slug}#{num}', dict(self.views[num])), self.approval)[1]
        with patch.dict(G, pr_approved=view):
            self.tick()
            self.assertEqual(self.attempts, [])
            self.check('49', 499, 1, 491, conclusion='SUCCESS')   # the approval is still there once they finish
            self.tick()
            self.tick()
        self.assertEqual(len(self.wakes), 1, self.wakes)
        self.assertIn('approved in review', self.wakes[0])

    def run_file(self, name, text=None, result=None, age=0):
        folder = self.home / '.local/state/claude-runs'
        folder.mkdir(parents=True, exist_ok=True)
        for suffix, body in (('.status', text), ('.json', result)):
            if body is not None:
                (folder / (name + suffix)).write_text(body)
                os.utime(folder / (name + suffix), (time.time() + age, time.time() + age))

    def test_finished_detached_run_wakes_its_card_once(self):
        self.since = time.time() - 60
        self.reason = ('Waiting for the Claude Code run (~/.local/state/claude-runs/repo-issue-7-r1.status). '
                       'SCHEDULED_UNTIL=2099-01-01T00:00:00+02:00')
        self.run_file('repo-issue-7-r1', 'RUNNING')
        self.tick()
        self.assertEqual(self.attempts, [])
        self.run_file('repo-issue-7-r1', 'BUILD_DONE\n')
        self.tick()
        self.tick()   # re-parked on the same finished run: no second wake
        self.assertEqual(len(self.wakes), 1, self.wakes)
        self.assertIn('repo-issue-7-r1 (BUILD_DONE)', self.wakes[0])
        self.run_file('repo-issue-7-r1', 'BUILD_DONE', age=5)   # a new run under the same name wakes again
        self.tick()
        self.assertEqual(len(self.wakes), 2, self.wakes)

    def test_run_wake_needs_a_fresh_complete_result(self):
        self.since = time.time() - 60
        self.reason = 'Waiting on runs repo-issue-8 and repo-issue-9-r2 to finish. SCHEDULED_UNTIL=2099-01-01T00:00:00Z'
        self.run_file('repo-issue-8', 'DONE', age=-3600)   # finished before the park: not news while the other runs
        self.run_file('repo-issue-9-r2', 'QUEUED')
        self.run_file('repo-issue-9', 'DONE')   # a different run whose name is a prefix of a named one
        self.tick()
        self.assertEqual(self.attempts, [])
        (self.home / '.local/state/claude-runs/repo-issue-9-r2.status').unlink()
        self.run_file('repo-issue-9-r2', result='{"type": "result"', age=-3600)   # older than the park
        self.tick()
        self.run_file('repo-issue-9-r2', result='partial output {"type": "res', age=600)   # still being written
        self.tick()
        self.assertEqual(self.attempts, [])
        self.run_file('repo-issue-9-r2', result='{"type": "result", "is_error": false}', age=600)   # tick() moves the park on
        self.tick()
        self.assertEqual(len(self.wakes), 1, self.wakes)
        self.assertIn('repo-issue-9-r2 (result written)', self.wakes[0])
        self.assertNotIn('repo-issue-9 ', self.wakes[0])

    def test_each_of_several_named_runs_wakes_the_card_as_it_finishes(self):
        # 24 Dec: a card parked on three independent runs slept an hour after the first one ended
        self.since = time.time() - 60
        self.reason = 'Waiting on runs repo-issue-8 and repo-issue-9-r2. SCHEDULED_UNTIL=2099-01-01T00:00:00Z'
        self.run_file('repo-issue-8', 'RUNNING')
        self.run_file('repo-issue-9-r2', 'QUEUED')
        self.tick()
        self.assertEqual(self.attempts, [])
        self.run_file('repo-issue-8', 'DONE')
        self.tick()
        self.assertEqual(len(self.wakes), 1, self.wakes)
        self.assertIn('repo-issue-8 (DONE)', self.wakes[0])
        self.assertNotIn('repo-issue-9-r2', self.wakes[0])
        self.since = time.time() + 1   # re-parked with the same reason: the finished run is old news
        self.tick()
        self.assertEqual(len(self.wakes), 1, self.wakes)
        self.run_file('repo-issue-9-r2', 'DONE', age=5)
        self.tick()
        self.tick()
        self.assertEqual(len(self.wakes), 2, self.wakes)
        self.assertIn('repo-issue-9-r2 (DONE)', self.wakes[1])

    def test_qa_label_does_not_answer_a_wait_for_a_persons_yes(self):
        view = {'state': 'OPEN', 'headRefOid': HEAD, 'reviewDecision': '', 'comments': [], 'reviews': [],
                'labels': [{'name': 'qa-passed'}]}

        def gh(cmd, **kw):
            return (0, '[[]]') if 'api' in cmd else (0, json.dumps(view))
        cfg = {'qa_passed_releases': True, 'github_owner': 'sam', 'agent_github_logins': ['bot']}
        with patch.dict(G, run=gh, load=lambda n, d: cfg):
            self.assertIs(PR_APPROVED(REPO, '49', self.since, 'sam')[0], True)
            self.assertIs(PR_APPROVED(REPO, '49', self.since, 'sam', True)[0], False)
            view['comments'] = [{'author': {'login': 'sam'}, 'authorAssociation': 'OWNER', 'createdAt': '2099-01-01T00:00:00Z', 'body': 'approved'}]
            ok, why = PR_APPROVED(REPO, '49', self.since, 'sam', True)
            self.assertIs(ok, True)
            self.assertIn('approved in a comment by sam', why)
            cfg.pop('github_owner')   # any person of the repository may approve, a stranger on a public one may not
            view['comments'][0].update(author={'login': 'stranger'}, authorAssociation='NONE')
            self.assertIs(PR_APPROVED(REPO, '49', self.since, None, True)[0], False)
            view['comments'][0]['authorAssociation'] = 'MEMBER'
            self.assertIs(PR_APPROVED(REPO, '49', self.since, None, True)[0], True)

    def test_binary_change_is_a_change(self):
        diff = "diff --git a/w.jar b/w.jar\nindex {}..{} 100644\nBinary files a/w.jar and b/w.jar differ\n"
        ids = {}
        for sha, old, new in (("s1", "aaa", "bbb"), ("s2", "ccc", "bbb"), ("s3", "aaa", "ddd")):
            self.diffs[sha] = diff.format(old, new)
            ids[sha] = G['pr_diff_id'](REPO, "main", sha)
        self.assertEqual(ids["s1"], ids["s2"])   # only the base moved
        self.assertNotEqual(ids["s1"], ids["s3"])


if __name__ == '__main__':
    unittest.main()
