"""hermes-restart-idle: the short wait restarts counting when Kanban tasks clear (2026-12-15 reboot gave up at once)."""
import importlib.machinery
import importlib.util
import os
import sys
import unittest
from unittest.mock import patch

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hermes-restart-idle")
loader = importlib.machinery.SourceFileLoader("hri", PATH)
spec = importlib.util.spec_from_loader("hri", loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)


class MaxWait(unittest.TestCase):
    def run_main(self, tasks_until, cron_until, argv):
        clock = [1_000_000.0]
        t0 = clock[0]
        self.logs, self.reports, self.sys = [], [], []
        mocks = dict(
            recover_stale=lambda: None, live_leases=lambda now: 0, last_inbound=lambda: 0.0,
            kanban_running=lambda: 2 if clock[0] - t0 < tasks_until else 0,
            cron_busy=lambda now, **k: 1 if clock[0] - t0 < cron_until else 0,
            coding_runs=lambda now: 0, background_procs=lambda: 0, drain_start=lambda until: False,
            drain_end=lambda: None, report=self.reports.append, log=self.logs.append,
            systemctl=lambda *a: self.sys.append(a) or type("R", (), {"stdout": ""})(),
            restore_extras=lambda: None,
        )
        with patch.multiple(m, **mocks), patch.object(m.time, "time", lambda: clock[0]), \
                patch.object(m.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s)), \
                patch.object(m.os, "sync", lambda: None), patch.object(m.signal, "signal", lambda *a: None), \
                patch.object(sys, "argv", ["hermes-restart-idle", *argv]):
            rc = m.main()
        return rc, clock[0] - t0

    def test_cron_after_long_kanban_drain_is_waited_for(self):
        # Kanban busy 100 min, then a cron run for 2 more minutes: reboot once it ends, don't give up at 100 min.
        rc, _ = self.run_main(6000, 6120, ["--reboot"])
        self.assertEqual(rc, 0)
        self.assertIn(("reboot",), self.sys)
        self.assertEqual(self.reports, [])

    def test_still_gives_up_after_short_wait_once_cleared(self):
        rc, elapsed = self.run_main(6000, 10 ** 9, ["--reboot"])
        self.assertEqual(rc, 3)
        self.assertGreaterEqual(elapsed, 6000 + 1800)
        self.assertLess(elapsed, 6000 + 1800 + 60)

    def test_no_kanban_keeps_the_short_wait_from_start(self):
        rc, elapsed = self.run_main(0, 10 ** 9, ["--reboot"])
        self.assertEqual(rc, 3)
        self.assertLess(elapsed, 1800 + 60)

    def test_kanban_cap_unchanged(self):
        rc, elapsed = self.run_main(10 ** 9, 0, ["--reboot"])
        self.assertEqual(rc, 3)
        self.assertLess(elapsed, 3 * 3600 + 60)


if __name__ == "__main__":
    unittest.main()
