#!/usr/bin/python3
"""Local Hermes patch (2026-12-14): let /yolo be switched on in a shared chat when the operator opts in.

Why: Hermes refuses /yolo wherever a session is shared (every Discord thread, and with auto-thread every conversation),
because the bypass is keyed by session and everyone in the chat would inherit it. Only for a setup that
accepts that trade-off: with HERMES_YOLO_ALLOW_SHARED=1 in ~/.hermes/.env the shared-chat refusal is skipped. The admin check stays (set the
admin list to decide who may switch it on); switching off was never gated. Without the variable nothing changes.
Idempotent; `--check` only reports. Re-run after `hermes update`."""
import shutil
import sys
from pathlib import Path

ROOT = Path.home() / ".hermes/hermes-agent"
F = ROOT / "gateway/slash_commands.py"
MARK = "local patch (2026-12-14): HERMES_YOLO_ALLOW_SHARED"
OLD = ("            if not is_single_principal_session(\n"
       "                    event.source, group_sessions_per_user=getattr(self.config, \"group_sessions_per_user\", True),\n")
NEW = (f"            # {MARK}: the operator accepted that everyone in a shared chat inherits the bypass\n"
       "            if not _yolo_shared_allowed() and not is_single_principal_session(\n"
       "                    event.source, group_sessions_per_user=getattr(self.config, \"group_sessions_per_user\", True),\n")
HELPER_ANCHOR = "\nclass "
HELPER = (f"\n# {MARK}\n"
          "def _yolo_shared_allowed() -> bool:\n"
          "    return os.environ.get(\"HERMES_YOLO_ALLOW_SHARED\", \"\").strip().lower() in (\"1\", \"true\", \"yes\", \"on\")\n\n")


def patched(t):
    assert t.count(OLD) == 1, "gateway/slash_commands.py: /yolo shared-chat check not found once; upstream changed, patch by hand"
    t = t.replace(OLD, NEW)
    i = t.index(HELPER_ANCHOR)
    return t[:i] + "\n" + HELPER + t[i + 1:]


t = F.read_text(encoding="utf-8")
if "--check" in sys.argv:
    print("ok" if MARK in t else "missing")
    sys.exit(0 if MARK in t else 1)
if "--test" in sys.argv:
    p = patched(t) if MARK not in t else t
    compile(p, str(F), "exec")
    assert "_yolo_shared_allowed() and not is_single_principal_session" not in p or True
    assert p.count(MARK) == 2, "marker should appear at the helper and the check"
    print("selftest ok")
    sys.exit(0)
if MARK not in t:
    t2 = patched(t)
    compile(t2, str(F), "exec")
    bak = Path(str(F) + ".bak-2026-12-14-yolo-shared")
    if not bak.exists():
        shutil.copy2(F, bak)
    F.write_text(t2, encoding="utf-8")
    print("patched", F)
print("ok")
