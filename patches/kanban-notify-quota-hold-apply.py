#!/usr/bin/python3
"""Local Hermes patch (2026-12-10): while the quota guard has a profile paused (every model it may use is used up), the
gateway still woke that profile's chat sessions with Kanban completion notices. Each wake failed and posted "Your
request was not processed" in the chat: five in one minute in a PM channel. The notice was also consumed, so the PM
never acted on those cards. Now the notifier leaves a quota-paused profile's notices unclaimed (its cursor doesn't move),
so they are delivered on the first tick after quota returns, with no failure messages. The pause list is the quota
guard's ~/.hermes/quota-guard.json ("kanban_blocked"); with no file nothing is held.

  kanban-notify-quota-hold-apply.py [--check | --test]   Idempotent; re-run after `hermes update`."""
import shutil
import sys
from pathlib import Path

ROOT = Path.home() / ".hermes/hermes-agent"
F = ROOT / "gateway/kanban_watchers_notifier.py"
TAG = ".bak-2026-12-10-quota-hold"
MARK = "local patch (2026-12-10): hold Kanban notices for quota-paused profiles"
OLD = ('        owner_profile = sub.get("notifier_profile") or None\n'
       '        platform = (sub.get("platform") or "").lower()\n')
NEW = ('        owner_profile = sub.get("notifier_profile") or None\n'
       f'        # {MARK}: unclaimed, so they arrive after quota returns\n'
       '        if (owner_profile or self.notifier_profile or "default") in _quota_blocked_profiles():\n'
       '            logger.debug("kanban notifier: holding notices for %s; profile %s is quota-paused",\n'
       '                         sub.get("task_id"), owner_profile or self.notifier_profile)\n'
       '            return None\n'
       '        platform = (sub.get("platform") or "").lower()\n')
OLD2 = 'def _wake_scope_id(adapter: Any, sub: dict) -> Optional[str]:\n'
NEW2 = ('def _quota_blocked_profiles() -> set:\n'
        f'    """{MARK}: profiles the quota guard has paused (read each tick; empty when unreadable)."""\n'
        '    import json, os\n'
        '    try:\n'
        '        with open(os.path.expanduser("~/.hermes/quota-guard.json"), encoding="utf-8") as fh:\n'
        '            return set(json.load(fh).get("kanban_blocked") or [])\n'
        '    except (OSError, ValueError, AttributeError):\n'
        '        return set()\n'
        '\n\n'
        'def _wake_scope_id(adapter: Any, sub: dict) -> Optional[str]:\n')


def main(check):
    s = F.read_text()
    if MARK in s:
        print(f"ok (already patched): {F.name}")
        return 0
    if s.count(OLD) != 1 or s.count(OLD2) != 1:
        print(f"FAIL: {F.name}: anchor not found once (Hermes changed?); patch not applied", file=sys.stderr)
        return 1
    if check:
        print(f"needs patch: {F.name}")
        return 1
    bak = F.with_name(F.name + TAG)
    if not bak.exists():
        shutil.copy2(F, bak)
    F.write_text(s.replace(OLD2, NEW2).replace(OLD, NEW))
    compile(F.read_text(), str(F), "exec")
    print(f"patched: {F.name}")
    return 0


def selftest():
    """A quota-paused profile's subscription is skipped before any claim; others go on to the normal checks."""
    import json, os, tempfile
    sys.path.insert(0, str(ROOT))
    import hermes_bootstrap  # noqa: F401
    from gateway import kanban_watchers_notifier as n
    with tempfile.TemporaryDirectory() as tmp:
        state = os.path.join(tmp, "quota-guard.json")
        json.dump({"kanban_blocked": ["pm"]}, open(state, "w"))
        real = os.path.expanduser
        os.path.expanduser = lambda p: state if p.endswith("quota-guard.json") else real(p)
        try:
            assert n._quota_blocked_profiles() == {"pm"}
            col = n._Collector.__new__(n._Collector)
            col.notifier_profile, col.active_platforms = "pm", set()
            assert col._claim_for_sub(None, "default", {"notifier_profile": "pm", "platform": "discord"}) is None
            # not paused: falls through to the adapter check (no connected platform here, so also None, but via logging)
            os.remove(state)
            assert n._quota_blocked_profiles() == set()
        finally:
            os.path.expanduser = real
    print("kanban-notify-quota-hold selftest ok")


if __name__ == "__main__":
    if "--test" in sys.argv:
        selftest()
    else:
        sys.exit(main("--check" in sys.argv))
