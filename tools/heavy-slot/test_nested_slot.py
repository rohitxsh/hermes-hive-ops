"""Exercise wrapper rejection with real but isolated lock scopes (no team jobs)."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SLOT = Path(os.environ.get("TEST_HEAVY_SLOT", Path(__file__).with_name("heavy-slot"))).resolve()
PYTHON = str(Path(sys.executable).resolve())


class NestedSlotTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.state = Path(scratch.name)
        self.env = dict(os.environ, HEAVY_SLOT_DIR=str(self.state), HEAVY_SLOT_QUICK_FREE_MB="0")

    def slot(self, *cmd):
        return subprocess.run([PYTHON, SLOT, *cmd], env=self.env, capture_output=True, text=True, timeout=8)

    def test_direct_wrapper_is_rejected(self):
        result = self.slot("--", SLOT, "--wait", "0", "--", "true")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("use one heavy-slot wrapper", result.stderr)
        self.assertFalse((self.state / "heavy-slot-queue").exists())

    def test_indirect_wrapper_is_rejected_even_when_environment_is_reset(self):
        result = self.slot("--", "sh", "-c", '"$@"; exit $? ', "sh", "env", "-i",
                           f"HEAVY_SLOT_DIR={self.state}", "PATH=/usr/bin:/bin", PYTHON, SLOT,
                           "--wait", "0", "--", "true")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("use one heavy-slot wrapper", result.stderr)
        self.assertEqual(list((self.state / "heavy-slot-queue").iterdir()), [])
        self.assertEqual(self.slot("--", "true").returncode, 0)

    def test_outer_quick_wrapper_is_rejected(self):
        # An independent process holding the long slot is legitimate; the quick
        # wrapper takes the side slot, and its own descendant must not queue.
        launcher = [PYTHON, SLOT, "--quick", "--", "env", PYTHON, SLOT, "--wait", "0", "--", "true"]
        import time
        ready = self.state / "ready"
        holder = subprocess.Popen(["sh", "-c", 'flock "$1" sh -c \'touch "$1"; exec sleep 30\' sh "$2"',
                                   "sh", str(self.state / "heavy-tests.lock"), str(ready)], start_new_session=True)
        try:
            deadline = time.monotonic() + 4
            while not ready.exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(ready.exists())
            result = subprocess.run(launcher, env=self.env, capture_output=True, text=True, timeout=8)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("use one heavy-slot wrapper", result.stderr)
        finally:
            import signal
            os.killpg(holder.pid, signal.SIGTERM)
            holder.wait(timeout=5)

    def test_diagnostics_work_under_a_wrapper(self):
        result = self.slot("--", "env", PYTHON, SLOT, "--status")
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
