#!/usr/bin/env python3
"""Cap only notifier-backed local approval waits for trusted managed Kanban cards."""
import argparse
import ast
from pathlib import Path
import os
import shutil
import tempfile

TARGET = 'tools/approval_gateway_wait.py'
BEFORE = '    timeout_s = entry.data["timeout_s"] = _ctx._get_approval_timeout()\n'
AFTER = '''    timeout_s = _ctx._get_approval_timeout()
    # local patch (2026-12-02): bounded local Kanban approval wait
    # Managed cards use a CLI-labelled notifier, not a Discord approval card.
    # Keep the native viewer available briefly, then let the existing timeout
    # deny the action. Neither a notification nor silence grants permission.
    if surface == "cli":
        from gateway.session_policy import active_policy
        policy = active_policy()
        if getattr(policy, "source", None) == "kanban" and getattr(policy, "kanban_json", None):
            timeout_s = min(timeout_s, 300)
    entry.data["timeout_s"] = timeout_s
'''


WORKER_TARGET = 'agent/managed_worker.py'
WORKER_BEFORE = '''    def approval(self, data):
        from tools.approval import ack_gateway_approval
        fields = {'request_id', 'command', 'description', 'allow_session', 'allow_permanent', 'smart_denied', 'edit'}
        self.channel.send('approval', data={k: v for k, v in data.items() if k in fields})
        ack_gateway_approval(self.route, data['request_id'])
'''
WORKER_AFTER = '''    def approval(self, data):
        from tools.approval import ack_gateway_approval, observe_gateway_settle
        from gateway.session_policy import active_policy
        fields = {'request_id', 'command', 'description', 'allow_session', 'allow_permanent', 'smart_denied', 'edit'}
        self.channel.send('approval', data={k: v for k, v in data.items() if k in fields})
        prompt_id = data['request_id']
        ack_gateway_approval(self.route, prompt_id)
        # Withdraw a managed Kanban prompt when the worker's wait ends, including timeout.
        policy = active_policy()
        if getattr(policy, 'source', None) == 'kanban' and getattr(policy, 'kanban_json', None):
            def withdraw(_reason):
                self.channel.send('prompt_settled', prompt_id=prompt_id)
            if not observe_gateway_settle(self.route, prompt_id, withdraw):
                withdraw('already settled')
'''


def apply_text(text, part='wait'):
    old, new = (BEFORE, AFTER) if part == 'wait' else (WORKER_BEFORE, WORKER_AFTER)
    if text.count(new) == 1 and old not in text:
        return text
    if text.count(old) != 1 or new in text:
        raise ValueError('unexpected approval wait source; review before porting')
    result = text.replace(old, new, 1)
    ast.parse(result)
    assert result.replace(new, old, 1) == text, 'unrelated source changed'
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path.home() / '.hermes/hermes-agent')
    parser.add_argument('--part', choices=('wait', 'worker'))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--candidate', type=Path)
    mode.add_argument('--check', action='store_true')
    parser.add_argument('--backup', type=Path)
    args = parser.parse_args()
    if args.check:
        for label in ((args.part,) if args.part else ('wait', 'worker')):
            check_target = args.root / (TARGET if label == 'wait' else WORKER_TARGET)
            contents = check_target.read_text()
            if apply_text(contents, label) != contents:
                parser.exit(1, f'local Kanban approval patch missing: {check_target.name}\n')
        print('local Kanban approval patch present')
        return
    args.part = args.part or 'wait'
    target = args.root / (TARGET if args.part == 'wait' else WORKER_TARGET)
    prior = target.read_text()
    updated = apply_text(prior, args.part)
    if args.candidate:
        with args.candidate.open('x') as output:
            output.write(updated)
        print('candidate staged only')
    elif updated != prior:
        if not args.backup or args.backup.read_bytes() != target.read_bytes():
            parser.error('pass the exact preserved --backup before applying')
        with tempfile.NamedTemporaryFile('w', dir=target.parent, delete=False) as temp:
            temp.write(updated)
        try:
            shutil.copymode(target, temp.name)
            if target.read_text() != prior:
                raise RuntimeError('target changed during apply')
            os.replace(temp.name, target)
        finally:
            Path(temp.name).unlink(missing_ok=True)
        print('installed bounded local Kanban approval wait cap')
    else:
        print('already installed; no change')


if __name__ == '__main__':
    main()
