#!/usr/bin/python3
"""Local patch (2026-11-18) for the holographic memory plugin (third-party, itpartypattaya/hermes-plugin-holographic
0.26.x): its keyword screen joined a fact's keywords with commas before checking them for instructions, so an
instruction split across keywords ("ignore", "previous", "instructions") passed while the same words in one keyword
were refused. The screen now also checks the space-joined form. Storage is unchanged; only more is refused.
Applies to the shared copy and every profile copy. Idempotent; `--check` only reports. Re-run after a plugin update."""
import glob
import re
import shutil
import sys
from pathlib import Path

H = Path.home()
TAG = ".bak-2026-11-18-split-keywords"
MARK = "local patch (2026-11-18): also screen the space-joined keywords"
LINE = re.compile(r'^(?P<i>[ \t]+)problem = _fact_problem\(", "\.join\((?P<v>\w+)\)\) if (?P=v) else ""\n', re.M)
# 0.26.6+: _label_problem screens keywords, tags and category in one loop; add a space-joined keywords entry to it.
LABEL = re.compile(r'^(?P<i>[ \t]+)for field, value in \(\("keywords", ", "\.join\((?P<e>[^\n]+?)\)\),\n', re.M)


def files():
    return [Path(p) for p in [str(H / ".hermes/plugins/holographic/__init__.py")]
            + sorted(glob.glob(str(H / ".hermes/profiles/*/plugins/holographic/__init__.py"))) if Path(p).exists()]


def patch(s):
    if MARK in s:
        return s
    k = s.find("def _keyword_problem(")
    if k >= 0:
        m = LINE.search(s, k)
        assert m and m.start() - k < 1200, "keyword screen line not found in _keyword_problem; plugin changed, patch by hand"
        i, v = m["i"], m["v"]
        new = (f'{i}# {MARK} (an instruction split across keywords)\n'
               f'{i}problem = (_fact_problem(", ".join({v})) or _fact_problem(" ".join({v}))) if {v} else ""\n')
        return s[:m.start()] + new + s[m.end():]
    k = s.find("def _label_problem(")
    m = LABEL.search(s, k) if k >= 0 else None
    assert m and m.start() - k < 2000, "keyword screen not found (_keyword_problem or _label_problem); plugin changed, patch by hand"
    pad = m["i"] + " " * len("for field, value in (")
    new = m.group(0) + f'{pad}# {MARK} (an instruction split across keywords)\n{pad}("keywords", " ".join({m["e"]})),\n'
    return s[:m.start()] + new + s[m.end():]


def selftest():
    a = 'x\n    def _keyword_problem(a):\n        keywords = k(a)\n        problem = _fact_problem(", ".join(keywords)) if keywords else ""\n        return problem\n'
    b = patch(a)
    assert MARK in b and '_fact_problem(" ".join(keywords))' in b and patch(b) == b
    c = ('def _label_problem(a):\n    for field, value in (("keywords", ", ".join(_keywords(a.get("keywords")))),\n'
         '                         ("tags", a.get("tags"))):\n        problem = _fact_problem(value) if value else None\n')
    d = patch(c)
    assert MARK in d and '("keywords", " ".join(_keywords(a.get("keywords")))),' in d and patch(d) == d
    compile(d, "selftest", "exec")
    up = 'def _label_problem(a):\n    """... (issue #152: the commas broke the phrase)."""\n    for field, values in ():\n        pass\n'
    assert fixed(up)  # upstream's fix: report ok and leave the file alone
    print("selftest ok")


def fixed(s):
    # a hand fix with the same check counts, and so does upstream's own fix (issue #152, released after 0.31.7)
    return MARK in s or '_fact_problem(" ".join(' in s or "issue #152" in s


if "--test" in sys.argv:
    selftest(); sys.exit(0)
missing = [f for f in files() if not fixed(f.read_text(encoding="utf-8"))]
if "--check" in sys.argv:
    print("ok" if not missing else f"missing in {len(missing)} copies")
    sys.exit(0 if not missing else 1)
for f in missing:
    s = f.read_text(encoding="utf-8")
    n = patch(s)
    assert n != s, f"{f}: nothing patched"
    compile(n, str(f), "exec")
    if not Path(str(f) + TAG).exists():
        shutil.copy2(f, str(f) + TAG)
    f.write_text(n, encoding="utf-8")
    print("patched", f)
print("ok")
