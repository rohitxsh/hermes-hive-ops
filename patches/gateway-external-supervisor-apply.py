#!/usr/bin/env python3
"""Recognize the existing external gateway unit (agent-worker@hermes, launched by ~/agents/hermes/run) without controlling it.

Written by a VM's admin assistant on 2026-11-30 after a restart where a client started an unmanaged gateway before
systemd's successor was ready; generalised on 2026-12-01 (home, user and launcher from this machine).

Use --stage PATH to create a candidate only, --check to verify the installed patch,
and an argument-free run to apply with a dated backup. The read-only bridge is
limited to this specific default home; all native ownership checks stay intact.
"""
from argparse import ArgumentParser
from datetime import date
import os
from pathlib import Path
import shutil
import tempfile

TARGET = Path.home() / '.hermes/hermes-agent/hermes_cli/gateway_runtime_service.py'
ANCHOR = '''    if not any(_exists(p) for p in installed):
        return None
'''
REPLACEMENT = '''    if not any(_exists(p) for p in installed):
        return _external_systemd_unit(home, deadline)
'''
HOOK = 'def _systemd(home: Path, deadline: float) -> ExistingService | None:\n'

def main():
    parser = ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--check', action='store_true')
    modes.add_argument('--stage', type=Path)
    args = parser.parse_args()
    original = TARGET.read_text(encoding='utf-8')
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
    compile(candidate, str(TARGET), 'exec')
    if args.stage:
        with args.stage.open('x', encoding='utf-8') as stream:
            stream.write(candidate)
        print(args.stage)
        return 0

    backup = TARGET.with_name(f'{TARGET.name}.bak-{date.today():%Y-%m-%d}')
    if backup.exists() and backup.read_bytes() != original.encode():
        raise SystemExit('Dated backup differs from current source; did not edit')
    if not backup.exists():
        shutil.copy2(TARGET, backup)
    if backup.read_bytes() != original.encode():
        raise SystemExit('Backup does not match the original source; did not edit')
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=TARGET.parent,
                                     prefix=f'.{TARGET.name}.', delete=False) as stream:
        staged = Path(stream.name)
        try:
            stream.write(candidate)
            stream.flush()
            os.fsync(stream.fileno())
            os.chmod(staged, TARGET.stat().st_mode & 0o777)
            if TARGET.read_bytes() != original.encode():
                raise SystemExit('Installed source changed during staging; did not edit')
            os.replace(staged, TARGET)
        finally:
            staged.unlink(missing_ok=True)
    if TARGET.read_bytes() != candidate.encode():
        raise SystemExit('Installed readback differs from the candidate')
    print(f'patched {TARGET}; rollback: {backup}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
