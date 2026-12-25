#!/usr/bin/python3
"""Local Hermes patch (2026-12-25): say when a shrunk image is too small to read. vision_analyze halves a tall or wide
image until its long side is at most 1568 px, so a full-page phone screenshot (360x8960) reaches the model 64 px wide.
The scale note gave only the coordinate factors, and agents judged UI checks on it (one project: 22 of 34 shrunk images in
a week). The note now also tells the agent to look again in pieces with `region`, which keeps full resolution.
Idempotent; `--check` only reports; `--test` checks the patched function. Re-run after `hermes update`."""
import shutil
import sys
from pathlib import Path

ROOT = Path.home() / ".hermes/hermes-agent"
MARK = "local patch (2026-12-25): shrunk image hint"
F = ROOT / "tools/vision_tools.py"
OLD = '''                     f"multiply {axes} to map back to the original image.")
    if crop_offset:
'''
NEW = f'''                     f"multiply {{axes}} to map back to the original image.")
        # {MARK}
        if min(nw, nh) < 300 and max(fx, fy) >= 2:
            parts.append("Text and small details are probably unreadable at this size: don't judge them from this "
                         "view. Call vision_analyze again with region=[x1, y1, x2, y2] in original pixels, one "
                         "piece at a time: at most 1500 px per side, smaller if it is shrunk again.")
    if crop_offset:
'''
TAG = ".bak-2026-12-25-shrunkhint"

t = F.read_text(encoding="utf-8")
if "--check" in sys.argv:
    ok = MARK in t
    print("ok" if ok else "missing")
    sys.exit(0 if ok else 1)
if "--test" in sys.argv:
    assert NEW in t and t.count(MARK) == 1, "patch not applied"
    compile(t, str(F), "exec")
    start = t.index("def _build_scale_note(")
    ns = {}
    exec("from typing import Optional\n" + t[start:t.index("\ndef ", start + 1)], ns)
    note = ns["_build_scale_note"]

    def scaled(ow, oh, nw, nh):
        return note(dict(orig_width=ow, orig_height=oh, new_width=nw, new_height=nh), None)
    assert "region=" in scaled(360, 8960, 64, 1592) and "5.62" in scaled(360, 8960, 64, 1592)
    assert "region=" in scaled(6804, 724, 850, 90)
    assert "region=" not in scaled(720, 1600, 360, 800)  # an ordinary phone screenshot stays readable
    assert note(None, None) is None and "region=" not in note(None, {"x": 1, "y": 2})
    print("selftest ok")
    sys.exit(0)
if MARK not in t:
    assert t.count(OLD) == 1, "vision_tools.py: anchor not found once; upstream changed, patch by hand"
    t = t.replace(OLD, NEW)
    compile(t, str(F), "exec")
    if not Path(str(F) + TAG).exists():
        shutil.copy2(F, str(F) + TAG)
    F.write_text(t, encoding="utf-8")
    print("patched", F)
print("ok")
