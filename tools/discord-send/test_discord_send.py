"""Local-only target-discovery regressions. Never queues or sends a message."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

LOADER = importlib.machinery.SourceFileLoader("discord_send", str(Path(__file__).with_name("discord-send")))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
send = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(send)


class KnownTargetsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=os.path.expanduser("~/.hermes/cache/scratch"))
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.home_patch = patch.object(send, "HOME", str(self.home))
        self.home_patch.start()
        self.addCleanup(self.home_patch.stop)

    def test_explicit_discord_route_needs_no_prior_conversation(self):
        (self.home / "channel_directory.json").write_text(json.dumps({
            "platforms": {"discord": [{"id": "200000000000000010", "type": "channel"}]}
        }))
        (self.home / "config.yaml").write_text(
            "gateway:\n  profile_routes:\n"
            "    - name: team-thread-qa\n      platform: discord\n"
            "      guild_id: '200000000000000020'\n"
            "      chat_id: '200000000000000010'\n"
            "      thread_id: '200000000000000030'\n      profile: team-qa\n"
        )
        self.assertEqual(send.known_targets(), {"200000000000000010", "200000000000000030"})


    def write_routes(self, routes):
        import yaml
        (self.home / "channel_directory.json").write_text(json.dumps({
            "platforms": {"discord": [{"id": "200000000000000010"}]}
        }))
        (self.home / "config.yaml").write_text(yaml.safe_dump({"gateway": {"profile_routes": routes}}))

    def test_unrelated_disabled_or_unknown_parent_routes_are_not_targets(self):
        base = {"platform": "discord", "profile": "team-qa", "chat_id": "200000000000000010"}
        variants = [
            {"platform": "telegram"}, {"enabled": False}, {"enabled": "false"},
            {"bot_profile": "other"}, {"profile": ""}, {"chat_id": "999999999999999999"},
            {"thread_id": True}, {"thread_id": 1.5}, {"thread_id": "123:123"},
            {"thread_id": "\u0661\u0662\u0663"}, {"thread_id": " 123"},
        ]
        routes = [dict(base, thread_id=str(200000000000000000 + i), **{k: v for k, v in variant.items() if k != "thread_id"})
                  for i, variant in enumerate(variants)]
        for route, variant in zip(routes, variants):
            route.update(variant)
        routes += ["not a route", None, {"platform": "discord", "guild_id": "777", "user_id": "888"}]
        self.write_routes(routes)
        self.assertEqual(send.known_targets(), {"200000000000000010"})

    def test_config_cannot_chain_unknown_parent_threads(self):
        self.write_routes([
            {"platform": "discord", "profile": "team-qa", "chat_id": "200000000000000010", "thread_id": "555"},
            {"platform": "discord", "profile": "team-qa", "chat_id": "555", "thread_id": "666"},
        ])
        self.assertEqual(send.known_targets(), {"200000000000000010", "555"})

    def test_broken_config_preserves_existing_directory_targets(self):
        self.write_routes([])
        for content in ("gateway: [", "[]", "gateway: []", "gateway:\n  profile_routes: invalid\n", ""):
            with self.subTest(content=content):
                (self.home / "config.yaml").write_text(content)
                self.assertEqual(send.known_targets(), {"200000000000000010"})

    def test_no_yaml_dependency_preserves_existing_targets(self):
        self.write_routes([])
        with patch.dict("sys.modules", {"yaml": None}):
            self.assertEqual(send.known_targets(), {"200000000000000010"})


class ReadabilityTests(unittest.TestCase):
    def test_untagged_and_owner_messages_pass(self):
        self.assertEqual(send.readability("Build 12 finished; handoff note on #4."), [])
        self.assertEqual(send.readability("From the owner: @here " + "word " * 120), [])

    def test_dense_ask_is_refused(self):
        msg = ("@here <@200000000000000001> Website sign-in: the engineering handoff on #4 is ready. Please record on #5 "
               "whether the provider-side control can be qualified before the one-PR fit check. " + "more " * 60 +
               "\n\ncc: <@200000000000000002> security")
        p = " | ".join(send.readability(msg))
        for want in ("words", "handoff", "qualified", "one-pr", "'Ask", "@here"):
            self.assertIn(want, p)

    def test_good_shape_passes(self):
        msg = ("Website – sign-in\nAsk (<@200000000000000001>): can you share the test phone number?\n"
               "Why: the sign-up check needs one.\nIf no answer by Fri: I'll use a dummy number.\n"
               "Details: handoff on [#4](https://example.com/4), AC3, t_0123abcd, 1,435–1,755 lines.\n"
               "cc: <@200000000000000002>")
        self.assertEqual(send.readability(msg), [])
        self.assertEqual(send.readability("@here Release 1.2 is live for everyone."), [])
        self.assertEqual(send.readability("FYI <@200000000000000001>: the build is out, nothing needed."), [])


if __name__ == "__main__":
    unittest.main()
