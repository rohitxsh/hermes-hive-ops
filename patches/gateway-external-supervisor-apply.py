#!/usr/bin/env python3
"""Recognize the existing external gateway unit (agent-worker@hermes, launched by ~/agents/hermes/run) without controlling it.

Written by a VM's admin assistant on 2026-11-30 after a restart where a client started an unmanaged gateway before
systemd's successor was ready; generalised on 2026-12-01 (home, user and launcher from this machine).

Use --stage PATH to create a candidate only, --check to verify the installed patch,
and an argument-free run to apply with a dated backup; --root points at another
hermes-agent checkout (default ~/.hermes/hermes-agent). The read-only bridge is
limited to this account's default home; all native ownership checks stay intact.
Test: python3 gateway-external-supervisor-test.py (runs itself inside Hermes's runtime).
"""
from argparse import ArgumentParser
from datetime import date
import os
from pathlib import Path
import shutil
import tempfile

TARGET = 'hermes_cli/gateway_runtime_service.py'
ANCHOR = '''    if not any(_exists(p) for p in installed):
        return None
'''
REPLACEMENT = '''    if not any(_exists(p) for p in installed):
        return _external_systemd_unit(home, deadline)
'''
HOOK = 'def _systemd(home: Path, deadline: float) -> ExistingService | None:\n'
HELPER = '''def _external_systemd_unit(home: Path, deadline: float) -> ExistingService | None:
    """Wait for this machine's existing agent-worker@hermes service; never start it or a competing daemon."""
    import getpass
    from hermes_constants import account_default_hermes_home

    expected_home = (Path.home() / ".hermes").resolve()
    fragment = Path("/etc/systemd/system/agent-worker@.service")
    if home.resolve() != expected_home or account_default_hermes_home().resolve() != expected_home:
        return None
    if not _exists(fragment):
        return None

    unit = "agent-worker@hermes.service"
    launcher = str(Path.home() / "agents/hermes/run")
    result = _run(["systemctl", "show", "--no-pager", "-p",
                   "Id,LoadState,UnitFileState,User,FragmentPath,ExecStart,ActiveState", unit], deadline)
    if result.returncode:
        raise RuntimeStartError("service_manager_unavailable")
    props = {}
    for line in result.stdout.splitlines():
        key, sep, value = line.partition("=")
        if not sep or key in props:
            raise RuntimeStartError("service_identity_unverified")
        props[key] = value
    if props.get("UnitFileState") in {"masked", "masked-runtime"}:
        raise RuntimeStartError("service_masked")
    expected = {"Id": unit, "LoadState": "loaded", "User": getpass.getuser(), "FragmentPath": str(fragment)}
    command = props.get("ExecStart", "")
    if (any(props.get(key) != value for key, value in expected.items())
            or not command.startswith(f"{{ path={launcher} ; argv[]={launcher} ; ")
            or command.count("{") != 1 or command.count("}") != 1 or not command.endswith("}")):
        raise RuntimeStartError("service_identity_unverified")

    state = props.get("ActiveState")
    if state in {"active", "activating", "reloading"}:
        # Even if its control socket is not ready, systemd alone owns boot. The
        # caller's unchanged discovery loop must still observe a live ready owner.
        return ExistingService("systemd", (), running=True)
    if state == "deactivating":
        raise RuntimeStartError("service_draining", "draining")
    if state == "failed":
        raise RuntimeStartError("service_failed")
    if state == "inactive":
        raise RuntimeStartError("service_not_running", detail=f"{unit} is inactive; no unmanaged gateway was started")
    raise RuntimeStartError("service_state_unknown")


'''


def main():
    parser = ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--check', action='store_true')
    modes.add_argument('--stage', type=Path)
    parser.add_argument('--root', type=Path, default=Path.home() / '.hermes/hermes-agent')
    args = parser.parse_args()
    target = args.root / TARGET
    original = target.read_text(encoding='utf-8')
    present = original.count(HELPER + HOOK) == 1 and original.count(REPLACEMENT) == 1
    if args.check or (present and not args.stage):
        print('ok' if present else 'missing or drifted')
        return 0 if present else 1
    if present:
        candidate = original
    else:
        if original.count(ANCHOR) != 1 or original.count(HOOK) != 1 or '_external_systemd' in original:
            raise SystemExit('Expected clean source anchors changed; did not edit')
        candidate = original.replace(ANCHOR, REPLACEMENT, 1).replace(HOOK, HELPER + HOOK, 1)
    compile(candidate, str(target), 'exec')
    if args.stage:
        with args.stage.open('x', encoding='utf-8') as stream:
            stream.write(candidate)
        print(args.stage)
        return 0

    backup = target.with_name(f'{target.name}.bak-{date.today():%Y-%m-%d}')
    if backup.exists() and backup.read_bytes() != original.encode():
        raise SystemExit('Dated backup differs from current source; did not edit')
    if not backup.exists():
        shutil.copy2(target, backup)
    if backup.read_bytes() != original.encode():
        raise SystemExit('Backup does not match the original source; did not edit')
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=target.parent,
                                     prefix=f'.{target.name}.', delete=False) as stream:
        staged = Path(stream.name)
        try:
            stream.write(candidate)
            stream.flush()
            os.fsync(stream.fileno())
            os.chmod(staged, target.stat().st_mode & 0o777)
            if target.read_bytes() != original.encode():
                raise SystemExit('Installed source changed during staging; did not edit')
            os.replace(staged, target)
        finally:
            staged.unlink(missing_ok=True)
    if target.read_bytes() != candidate.encode():
        raise SystemExit('Installed readback differs from the candidate')
    print(f'patched {target}; rollback: {backup}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
