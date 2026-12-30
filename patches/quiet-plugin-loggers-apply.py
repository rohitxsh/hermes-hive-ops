#!/usr/bin/python3
"""Local Hermes patch (2026-12-07): plugin discovery runs in every per-minute script job and logs each plugin and
capability at INFO, so ~95% of agent.log was `hermes_cli.plugins` / `hermes_cli.plugin_capabilities` lines and real
lines scrolled out within hours. This adds both loggers to hermes_logging's _NOISY_LOGGERS (pinned at WARNING), so
their warnings and errors still show. Idempotent; `--check` reports; `--test` checks the patched list. Re-run after
`hermes update`; running processes keep the old level until they restart (the gateway at its next restart)."""
import ast
import shutil
import sys
from pathlib import Path

F = Path.home() / ".hermes/hermes-agent/hermes_logging.py"
MARK = "local patch (2026-12-07): quiet plugin discovery"
NAMES = ("hermes_cli.plugins", "hermes_cli.plugin_capabilities")
OLD = '    "charset_normalizer", "markdown_it",\n)\n'
NEW = ('    "charset_normalizer", "markdown_it",\n'
       f'    # {MARK}\n'
       '    "hermes_cli.plugins", "hermes_cli.plugin_capabilities",\n)\n')


def noisy(text):
    for node in ast.parse(text).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "_NOISY_LOGGERS" for t in node.targets):
            return ast.literal_eval(node.value)
    return ()


def selftest():
    have = noisy(F.read_text(encoding="utf-8"))
    assert all(n in have for n in NAMES) and "httpx" in have, have
    print(f"selftest ok {len(have)} loggers pinned at WARNING")


t = F.read_text(encoding="utf-8")
if "--check" in sys.argv:
    print("ok" if MARK in t else "missing")
    sys.exit(0 if MARK in t else 1)
if "--test" in sys.argv:
    selftest()
    sys.exit(0)
if MARK not in t:
    assert t.count(OLD) == 1, "hermes_logging._NOISY_LOGGERS: anchor not found once; upstream changed, patch by hand"
    t = t.replace(OLD, NEW)
    compile(t, str(F), "exec")
    assert all(n in noisy(t) for n in NAMES)
    bak = Path(str(F) + ".bak-2026-12-07-quietplugins")
    if not bak.exists():
        shutil.copy2(F, bak)
    F.write_text(t, encoding="utf-8")
    print("patched", F)
print("ok")
