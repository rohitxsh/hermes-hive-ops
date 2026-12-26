#!/usr/bin/env python3
"""Claude Code PreToolUse hook: stop direct shell references to its own sign-in file.

This catches accidental direct reads, not arbitrary code with access to the host's files. Claude Code's own sign-in
does not go through a tool hook, so it keeps working.

  claude-credential-guard.py --install    add the hook and the matching Read denies to ~/.claude/settings.json (keeps the rest)
  claude-credential-guard.py --selftest
"""
import json
import os
import re
import shutil
import sys
import tempfile
import time

DENY = ["Read(/etc/credstore.encrypted/**)", "Read(/run/credentials/**)", "Read(~/.hermes/auth.json)",
        "Read(~/.hermes/profiles/*/auth.json)", "Read(~/.claude/.credentials.json)", "Read(~/.codex/auth.json)"]


def check(raw):
    try:
        payload = json.loads(raw)
        command = payload["tool_input"]["command"]
        if payload["tool_name"] != "Bash" or not isinstance(command, str):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        return "Claude credential guard: could not validate Bash input."
    if re.search(r"(?<![\w.-])\.credentials\.json(?![\w.-])", command):
        return ("Claude credential guard: do not open the OAuth store, even for expiry. "
                "Use claude auth status to check sign-in.")
    return None


def install(path):
    """True when the settings file changed. A dated copy is kept; an unreadable file is left alone (the error shows)."""
    path = os.path.realpath(path)   # a linked settings file stays a link
    text = open(path).read() if os.path.exists(path) else "{}"
    settings = json.loads(text)
    deny = settings.setdefault("permissions", {}).setdefault("deny", [])
    deny += [d for d in DENY if d not in deny]
    pre = settings.setdefault("hooks", {}).setdefault("PreToolUse", [])
    if not any("claude-credential-guard.py" in h.get("command", "") for e in pre for h in e.get("hooks", [])):
        pre.append({"matcher": "Bash", "hooks": [{"type": "command", "timeout": 5,
                                                  "command": f"/usr/bin/python3 {os.path.abspath(__file__)}"}]})
    if settings == json.loads(text):
        return False
    if os.path.exists(path):
        shutil.copy2(path, f"{path}.bak-{time.strftime('%Y-%m-%d-%H%M%S')}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
    with os.fdopen(fd, "w") as fh:
        json.dump(settings, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    if os.path.exists(path):
        shutil.copymode(path, tmp)
    os.replace(tmp, path)
    return True


def selftest():
    def bash(command):
        return check(json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}))
    reason = bash("python3 -c \"read('/fixture/.claude/.credentials.json')\"")
    assert "auth status" in reason and "/fixture" not in reason
    for ok in ("claude auth status", "make test", "cat docs/credentials.json.example"):
        assert bash(ok) is None, ok
    assert check("not json") and check('{"tool_name": "Read", "tool_input": {"command": "x"}}')
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "settings.json")
        mine = {"model": "x", "permissions": {"deny": ["Read(/mine)"], "defaultMode": "auto"},
                "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "mine"}]}]}}
        json.dump(mine, open(p, "w"))
        assert install(p) and not install(p)   # the second time nothing changes
        got = json.load(open(p))
        assert got["model"] == "x" and got["permissions"]["defaultMode"] == "auto"
        assert got["permissions"]["deny"] == ["Read(/mine)", *DENY]
        assert got["hooks"]["PreToolUse"][0] == mine["hooks"]["PreToolUse"][0] and len(got["hooks"]["PreToolUse"]) == 2
        assert install(os.path.join(d, "new", "settings.json"))   # none yet
    print("claude-credential-guard selftest ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    elif sys.argv[1:] == ["--install"]:
        print("added to" if install(os.path.expanduser("~/.claude/settings.json")) else "already in", "~/.claude/settings.json")
    else:
        problem = check(sys.stdin.read())
        if problem:
            print(problem, file=sys.stderr)
            sys.exit(2)
