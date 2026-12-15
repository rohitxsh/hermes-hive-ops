"""attention: a card parked on a model quota wakes only once the gate would say ok (below cap - wrap margin)."""
import importlib.machinery
import importlib.util
import os
import sys
import types
import unittest
from unittest.mock import patch

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "attention")
loader = importlib.machinery.SourceFileLoader("attention_mod", PATH)
spec = importlib.util.spec_from_loader("attention_mod", loader)
a = importlib.util.module_from_spec(spec)
loader.exec_module(a)

REASON = "Waiting for the Claude weekly quota reset (resets Wed 15:29)"


def fake_q(weekly_used):
    return types.SimpleNamespace(AUTO_CAP=95.0, WEEKLY_CAP=95.0, WRAP_MARGIN=3.0,
                                 usage=lambda p: [{"label": "5-hour", "used": 10.0},
                                                  {"label": "weekly", "used": weekly_used}])


class QuotaWake(unittest.TestCase):
    def back(self, used):
        with patch.object(a, "_quota_lib", lambda: fake_q(used)):
            return a.quota_back(REASON)

    def test_wrap_up_zone_does_not_wake(self):
        self.assertIsNone(self.back(93.0))   # gate says "wrap up" at 92-95: 2026-12-15 false wake

    def test_below_wrap_line_wakes(self):
        self.assertIn("claude", self.back(91.0) or "")

    def test_explicit_caps_unchanged(self):
        self.assertIsNotNone(a.quota_back(REASON, usage=lambda p: [{"label": "weekly", "used": 93.0}], caps=(95, 95)))


if __name__ == "__main__":
    unittest.main()
