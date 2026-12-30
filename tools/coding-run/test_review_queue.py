import argparse
import os
from pathlib import Path
import runpy
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
RUNNER = runpy.run_path(str(HERE / 'coding-run'))['start'].__globals__
QUOTA_SCRIPT = HERE / 'quota-status'
if not QUOTA_SCRIPT.exists():
    QUOTA_SCRIPT = HERE.parent / 'quota' / 'quota-status'
sys.path.insert(0, str(QUOTA_SCRIPT.parent))   # quota_lib sits beside it
QUOTA = runpy.run_path(str(QUOTA_SCRIPT))
FULL = 'paused: 3 coding runs are already running (limit 3)'


class ReviewQueue(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        bin_dir = self.d / 'bin'
        bin_dir.mkdir()
        self.gate(bin_dir, FULL, 1)
        self.script(bin_dir / 'codex', 'test -z "$CODEX_API_KEY$OPENAI_API_KEY" || exit 90\nprintf "%s\\n" "$@"')
        changes = patch.dict(RUNNER, RUNS=str(self.d / 'runs'), PATH=f'{bin_dir}:{os.defpath}',
                             launch=lambda *args: (SimpleNamespace(pid=123), None), QUEUE_POLL=0)
        changes.start()
        self.addCleanup(changes.stop)
        self.bin_dir = bin_dir
        self.review = argparse.Namespace(name='review', cwd=tmp.name, heavy=False,
                                         argv=['codex', 'review', '--base', 'origin/main'])

    def script(self, path, body):
        path.write_text(f'#!/bin/sh\n{body}\n')
        path.chmod(0o700)

    def gate(self, bin_dir, answer, rc):
        self.script(bin_dir / 'quota-status', f'test "$*" = "--gate --codex-cli" || exit 2\nprintf "%s\\n" "{answer}"\nexit {rc}')

    def test_review_waits_and_then_preserves_argv_and_log(self):
        RUNNER['start'](self.review)
        self.assertTrue(RUNNER['state']('review').startswith(RUNNER['WAITING']))
        self.assertFalse(Path(RUNNER['paths']('review')['log']).exists())
        self.gate(self.bin_dir, 'ok', 0)
        with patch.dict(os.environ, CODEX_API_KEY='fixture', OPENAI_API_KEY='fixture'):
            RUNNER['execute']('review')
        self.assertEqual(RUNNER['state']('review'), 'DONE 0')
        self.assertEqual(Path(RUNNER['paths']('review')['log']).read_text().splitlines(), ['review', '--base', 'origin/main'])

    def test_queued_review_stops_if_only_paid_access_remains(self):
        RUNNER['start'](self.review)
        self.gate(self.bin_dir, 'ok api-key: subscription unavailable', 0)
        RUNNER['execute']('review')
        self.assertEqual(RUNNER['state']('review'), 'DONE 75')
        self.assertFalse(Path(RUNNER['paths']('review')['log']).exists())

    def test_refuses_review_during_real_pause(self):
        self.gate(self.bin_dir, 'paused: owner pause', 1)
        with self.assertRaises(SystemExit) as e:
            RUNNER['start'](self.review)
        self.assertEqual(e.exception.code, 3)
        self.assertFalse(RUNNER['state']('review'))

    def test_review_fails_closed_without_quota_gate(self):
        (self.bin_dir / 'quota-status').unlink()
        with self.assertRaises(SystemExit) as e:
            RUNNER['start'](self.review)
        self.assertEqual(e.exception.code, 3)
        self.assertFalse(RUNNER['state']('review'))

    def test_generic_command_is_not_quota_gated(self):
        self.review.argv = ['true']
        RUNNER['start'](self.review)
        self.assertFalse(RUNNER['state']('review').startswith(RUNNER['WAITING']))
        RUNNER['execute']('review')
        self.assertEqual(RUNNER['state']('review'), 'DONE 0')

    def test_running_review_counts_once_in_slot_limit(self):
        self.assertEqual(QUOTA['count_coding_runs']({
            20: (1, ['node', '/usr/local/bin/codex', 'review', '--base', 'origin/main']),
            21: (20, ['/opt/codex/codex', 'review', '--base', 'origin/main']),
            22: (1, ['codex', '--help']),
        }), 1)
        self.assertFalse(QUOTA['is_coding_cli'](['python3', '/bin/coding-run', 'exec', 'test', '--cwd', '.', '--', 'codex', 'review']))


if __name__ == '__main__':
    unittest.main()
