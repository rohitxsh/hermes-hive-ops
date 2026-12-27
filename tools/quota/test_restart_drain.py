"""The quota guard and hermes-restart-idle's Kanban drain don't undo each other."""
import importlib.util
import json
import os
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
import quota_lib as q

spec = importlib.util.spec_from_file_location("quota_guard", os.path.join(os.path.dirname(os.path.abspath(__file__)), "quota-guard.py"))
qg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qg)


class RestartDrain(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d, True)
        p = patch.object(q, "DRAIN", os.path.join(d, "drain.json"))
        p.start()
        self.addCleanup(p.stop)
        self.calls = []
        p = patch.object(qg, "hermes", lambda *a: self.calls.append(a) or subprocess.CompletedProcess(a, 0, "", ""))
        p.start()
        self.addCleanup(p.stop)

    def marker(self, pid, saved=("a", "b")):
        q.save_drain({"saved": list(saved), "pid": pid, "until": time.time() + 999})

    def test_live_drain_gets_the_allowlist_instead_of_the_config(self):
        with patch.object(q, "restart_drain", lambda: (json.load(open(q.DRAIN)), True)):
            self.marker(os.getpid())
            self.assertFalse(qg.set_kanban(["a"]))     # caller keeps its old state and retries next run
            self.assertFalse(qg.recover_drain())
        self.assertEqual(self.calls, [])
        self.assertEqual(json.load(open(q.DRAIN))["saved"], ["a"])

    def test_stale_drain_is_restored(self):
        self.marker(2 ** 22 + 7)                         # above pid_max: the run is gone
        self.assertEqual(q.restart_drain()[1], False)
        self.assertTrue(qg.recover_drain())
        self.assertEqual(self.calls, [("config", "set", "kanban.dispatch_profiles", '["a", "b"]')])
        self.assertFalse(os.path.exists(q.DRAIN))

    def test_no_drain_writes_the_config(self):
        self.assertFalse(qg.recover_drain())
        self.assertTrue(qg.set_kanban(["b", "a"]))
        self.assertEqual(self.calls, [("config", "set", "kanban.dispatch_profiles", '["a", "b"]')])

    def test_altered_config_is_noticed(self):
        with tempfile.TemporaryDirectory() as d, patch.object(q, "HERMES_DIR", d):
            self.assertFalse(qg.kanban_drifted(["a", "b"]))   # unreadable config: leave it alone
            for text, drifted in (("kanban: {dispatch_profiles: [b, a]}", False), ("kanban: {dispatch_profiles: [a]}", True),
                                  ("kanban: {}", True)):
                with open(os.path.join(d, "config.yaml"), "w") as fh:
                    fh.write(text)
                self.assertEqual(qg.kanban_drifted(["a", "b"]), drifted, text)


if __name__ == "__main__":
    unittest.main()
