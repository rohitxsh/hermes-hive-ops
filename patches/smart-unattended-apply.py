"""Local Hermes patch (2026-10-26; ported to Hermes v1.0.0 on 2026-12-08, owner: "run everything in smart mode"): approvals.cron_mode / unattended_mode /
single_query_mode accept "smart". In those unattended runs the smart guardian judges a flagged command or execute_code
script: APPROVE runs it, anything else is refused (nobody can answer an escalation). Hardline floors and deny rules still
apply first; other flagged tool/file actions stay denied in smart unattended runs. Paths are relative to ~/.hermes/hermes-agent.
--check changes nothing and exits 1 when any part is missing (update-hermes.sh restarts only when every check passes)."""
import os
import pathlib
import sys

os.chdir(os.path.expanduser("~/.hermes/hermes-agent"))

MARK = "local patch (vm-a 2026-10-26): smart unattended approvals"
NL = chr(10)
CHECK = "--check" in sys.argv[1:]


def sub(path, old, new):
    p = pathlib.Path(path)
    s = p.read_text()
    if new in s:
        return False
    if CHECK:
        sys.exit(f"missing in {path}: {old[:60]!r}")
    assert s.count(old) == 1, (path, old[:80], s.count(old))
    p.write_text(s.replace(old, new))
    return True


changed = []
# 2026-11-06 (0.23.0, upstream #141377): every unapproved finding counts, not just detect_dangerous_command's first
# match, so a permanently approved first rule can't hide a credential upload. Upgrade installs patched before that.
_OLD_SMART = f'''    if mode == "smart":  # {MARK}
        is_dangerous, pattern_key, description = detect_dangerous_command(command)
        if not is_dangerous or _is_permanently_approved(pattern_key):
            return None
        from approval.smart import _smart_verdict
        if _smart_verdict(command, description, pattern_key, [pattern_key], get_current_session_key()) == "approve":'''
_NEW_SMART = f'''    if mode == "smart":  # {MARK}
        pending = _unapproved_findings(command, _is_permanently_approved)  # all findings, as deny mode checks
        if pending is None:
            return None
        keys, description = pending
        from approval.smart import _smart_verdict
        if _smart_verdict(command, description, keys[0], keys, get_current_session_key()) == "approve":'''
_p = pathlib.Path("approval/gate.py")
if not CHECK and _OLD_SMART in _p.read_text():
    _p.write_text(_p.read_text().replace(_OLD_SMART, _NEW_SMART))
    changed.append(True)
changed.append(sub("approval/context.py",
    '        return "approve" if mode in {"approve", "off", "allow", "yes"} else "deny"',
    f'        if mode == "smart":  # {MARK}: guardian decides, escalations are refused' + NL +
    '            return "smart"' + NL +
    '        return "approve" if mode in {"approve", "off", "allow", "yes"} else "deny"'))
changed.append(sub("approval/gate.py",
    '''    """Deny-mode handling for one unattended context (cron / -q / webhook); None = allow."""
    if ctx.mode() != "deny":
        return None''',
    f'''    """Deny-mode handling for one unattended context (cron / -q / webhook); None = allow."""
    mode = ctx.mode()
{_NEW_SMART}
            return None
        return {{"approved": False, "message": ctx.block_message(
            f"Command flagged as dangerous ({{description}}) and the smart guardian did not approve it for an unattended run",
            noun="dangerous commands", advice="Find an alternative approach that avoids this command, or report it.")}}
    if mode != "deny":
        return None'''))
changed.append(sub("approval/gate.py",
    '''    contexts, denial = _unattended_scan(
        [ctx for ctx in _unattended_contexts() if not (ctx.name == "unattended" and is_ask)])
    if denial is not None:
        return _denied(
            f"BLOCKED: {tool} runs''',
    f'''    contexts, denial = _unattended_scan(
        [ctx for ctx in _unattended_contexts() if not (ctx.name == "unattended" and is_ask)])
    smart = next((ctx for ctx in contexts if ctx.mode() == "smart"), None) if denial is None else None
    if smart is not None:  # {MARK}: the guardian judges the whole script
        from approval.smart import _smart_verdict
        script = code if isinstance(code, str) else code()  # browser_exec builds its text on demand; may raise to refuse
        if _smart_verdict(f"{{tool}} <<'PY'{{chr(10)}}{{script}}{{chr(10)}}PY", description, pattern_key, [pattern_key],
                          get_current_session_key()) == "approve":
            return _approved()
        return _denied(
            f"BLOCKED by smart approval: this {{tool}} script was not approved for an unattended run. "
            + smart.exec_tail, pattern_key=pattern_key, description=description, outcome="blocked", noun="code",
        )
    if denial is not None:
        return _denied(
            f"BLOCKED: {{tool}} runs'''))
changed.append(sub("approval/gate.py",
    '''        contexts, denial = _unattended_scan()
        if denial is not None:
            message = deny_messages[denial.name]''',
    f'''        contexts, denial = _unattended_scan()
        if denial is None:  # {MARK}: flagged tool/file actions stay denied
            denial = next((ctx for ctx in contexts if ctx.mode() == "smart"), None)
        if denial is not None:
            message = deny_messages[denial.name]'''))
# Claude as guardian sometimes explains before the verdict ("Read-only, routine.\n\nAPPROVE"); an exact-match parse
# turned that into "escalate", which unattended runs refuse. Read the verdict from the last line instead.
changed.append(sub("approval/smart.py",
    '        return _VERDICTS.get(answer, "escalate")',
    f'        # {MARK}: the verdict is the last line (Claude sometimes explains first)' + NL +
    '        return _VERDICTS.get(answer.splitlines()[-1].strip(" .*`!"), "escalate")'))
print("present" if CHECK else "patched" if any(changed) else "already patched", changed)
