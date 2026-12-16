"""Offline test for gateway-external-supervisor-apply.py: replay the restart gap with no process, socket, or service writes.

Run with any python3: it re-runs itself inside Hermes's own runtime (`hermes --print-runtime-command`, read-only).
SUPERVISOR_CANDIDATE=<file from --stage> tests a staged candidate in this test's module namespace instead of the
installed module.
"""
import getpass
import json
from pathlib import Path
import os
import shutil
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

if 'hermes_bootstrap' not in sys.modules:
    # Hermes's modules need its runtime's interpreter, path and dependencies: swap only its final CLI dispatch.
    argv = json.loads(subprocess.check_output(
        [shutil.which('hermes') or str(Path.home() / '.local/bin/hermes'), '--print-runtime-command'], text=True))
    tail = "runpy.run_module('hermes_cli.main', run_name='__main__', alter_sys=True)"
    if argv[1:3] != ['-I', '-c'] or not argv[-1].endswith(tail):
        raise SystemExit('unexpected hermes runtime command; run this test from ~/.hermes/hermes-agent with its python')
    argv[-1] = argv[-1][:-len(tail)] + f"runpy.run_path({str(Path(__file__).resolve())!r}, run_name='__main__')"
    raise SystemExit(subprocess.call(argv))

from hermes_cli import gateway_runtime as runtime
from hermes_cli import gateway_runtime_service as service
from hermes_cli import gateway_runtime_start as start
from hermes_cli import gateway_runtime_multiplex as multiplex
import hermes_constants

# Stage a candidate in this test's module namespace, not in the live checkout.
if candidate := os.environ.get('SUPERVISOR_CANDIDATE'):
    exec(compile(Path(candidate).read_text(), candidate, 'exec'), vars(service))

ROOT = Path.home() / '.hermes'
FRAGMENT = Path('/etc/systemd/system/agent-worker@.service')
UNIT = 'agent-worker@hermes.service'
EXEC = str(Path.home() / 'agents/hermes/run')
ARGV = ('systemctl', 'show', '--no-pager', '-p', 'Id,LoadState,UnitFileState,User,FragmentPath,ExecStart,ActiveState', UNIT)


class RestartGap(unittest.TestCase):
    def setUp(self):
        self.props = dict(Id=UNIT, LoadState='loaded', UnitFileState='enabled', User=getpass.getuser(),
                          FragmentPath=str(FRAGMENT),
                          ExecStart=f'{{ path={EXEC} ; argv[]={EXEC} ; ignore_errors=no ; }}',
                          ActiveState='activating')
        self.calls, self.detached, self.seen = [], [], []
        self.ready = runtime.GatewayDiscovery('ready')
        for module, attr, value in [
                (hermes_constants, 'account_default_hermes_home', lambda: ROOT),
                (service, '_exists', lambda path, **_kw: path == FRAGMENT),
                (service, '_run', self.show),
                (runtime, '_overlay_owner_home', lambda home, **_kw: home),  # v1.0.5 added repair=
                (runtime, '_update_fenced', lambda homes, **_kw: False),
                (runtime, 'run_elsewhere_verdict', lambda home, **_kw: None),
                (runtime, '_starting_multiplexer_root', lambda home, **_kw: None),
                (runtime, '_awaited_root_refusal', lambda *a, **_kw: None),
                (multiplex, 'implied_host_root', lambda home, **_kw: ROOT if home.parent == ROOT / 'profiles' else None),
                (multiplex, 'multiplexer_serves_home', lambda home, **_kw: None),
                (start, 'stdio_log_size', lambda home, **_kw: 0),
                (service, 'refresh_ready_owner_launcher', lambda *a, **_kw: None),
                (runtime, 'discover_gateway_endpoint', self.discover),
                (start, 'spawn_unmanaged_gateway', self.spawn)]:
            self.enterContext(patch.object(module, attr, value))

    def show(self, argv, deadline, **kw):
        self.calls.append(tuple(argv))
        self.assertEqual(tuple(argv), ARGV, 'no start, restart, or signal command is permitted')
        return SimpleNamespace(returncode=0, stdout='\n'.join(f'{key}={val}' for key, val in self.props.items()))

    def discover(self, home, timeout, **_kw):
        self.seen.append(home)
        return runtime.GatewayDiscovery('absent') if len(self.seen) < 3 else self.ready

    def spawn(self, home, **kw):
        self.detached.append(home)
        # Baseline is not allowed to start anything; assert after the real ensure path returns.
        raise service.RuntimeStartError('fixture_detach_attempt')

    def assert_waits(self, home):
        result = runtime.ensure_gateway_runtime(home, timeout=1, idle_exit=True)
        self.assertFalse(self.detached, f'ensure tried to auto-spawn a competing gateway at {self.detached}')
        self.assertIs(result, self.ready)
        self.assertEqual(self.calls, [ARGV])

    def test_default_client_waits_for_systemd(self):
        self.assert_waits(ROOT)

    def test_named_client_waits_for_systemd(self):
        self.assert_waits(ROOT / 'profiles' / 'team-qa')

    def test_failed_or_unverified_service_never_permits_detached_fallback(self):
        template = self.props.copy()
        for key, value, reason in [
            ('ActiveState', 'inactive', 'service_not_running'),
            ('ActiveState', 'failed', 'service_failed'),
            ('ActiveState', 'deactivating', 'service_draining'),
            ('UnitFileState', 'masked', 'service_masked'),
            ('User', 'another-user', 'service_identity_unverified'),
            ('FragmentPath', '/run/systemd/system/wrong.service', 'service_identity_unverified'),
            ('ExecStart', '{ path=/other ; argv[]=/other ; }', 'service_identity_unverified'),
            ('ExecStart', f'{{ path={EXEC} ; argv[]={EXEC} --unknown ; }}', 'service_identity_unverified'),
            ('LoadState', 'not-found', 'service_identity_unverified'),
        ]:
            with self.subTest(key=key, value=value):
                self.props = {**template, key: value}
                self.calls.clear()
                self.seen.clear()
                self.detached.clear()
                result = runtime.ensure_gateway_runtime(ROOT, timeout=1, idle_exit=True)
                self.assertFalse(self.detached)
                self.assertEqual(result.reason_code, reason)
                self.assertEqual(self.calls, [ARGV])

    def test_unrelated_install_keeps_native_unmanaged_behavior(self):
        home = Path('/fixture-only/separate-hermes-install')
        result = runtime.ensure_gateway_runtime(home, timeout=1, idle_exit=True)
        self.assertEqual(result.reason_code, 'fixture_detach_attempt')
        self.assertEqual(self.detached, [home])
        self.assertFalse(self.calls)

    def test_service_probe_leaves_unrelated_named_home_to_native_logic(self):
        self.assertIsNone(service.discover_existing_gateway_service(ROOT / 'profiles' / 'fixture', deadline=10**10))
        self.assertFalse(self.calls)

    def test_supervised_running_means_wait_not_start(self):
        self.props['ActiveState'] = 'active'
        bound = service.discover_existing_gateway_service(ROOT, deadline=10**10)
        self.assertIsNotNone(bound)
        self.assertTrue(bound.running)
        service.start_existing_gateway_service(bound, deadline=10**10)
        self.assertEqual(self.calls, [ARGV])

    def test_missing_readiness_waits_to_deadline_without_spawning(self):
        with patch.object(runtime, 'discover_gateway_endpoint',
                          return_value=runtime.GatewayDiscovery('absent')):
            result = runtime.ensure_gateway_runtime(ROOT, timeout=0.12, idle_exit=True)
        self.assertEqual(result.reason_code, 'deadline')
        self.assertFalse(self.detached)
        self.assertEqual(self.calls, [ARGV])

    def test_unavailable_manager_does_not_fall_back_to_spawn(self):
        with patch.object(service, '_run', return_value=SimpleNamespace(returncode=1, stdout='')):
            result = runtime.ensure_gateway_runtime(ROOT, timeout=1, idle_exit=True)
        self.assertEqual(result.reason_code, 'service_manager_unavailable')
        self.assertFalse(self.detached)

    def test_installed_native_service_still_uses_native_identity_and_start_path(self):
        canonical = Path('/etc/systemd/system/hermes-gateway.service')
        calls = []

        def native_show(argv, deadline, **kw):
            calls.append(tuple(argv))
            if '--user' in argv:
                return SimpleNamespace(returncode=0, stdout='LoadState=not-found\n')
            if 'show-environment' in argv:
                return SimpleNamespace(returncode=0, stdout='')
            return SimpleNamespace(returncode=0, stdout='LoadState=loaded\nActiveState=inactive\nUnitFileState=enabled\n')

        from hermes_cli import gateway_runtime_service_identity as identity
        with patch.object(service, '_exists', lambda path: path in {canonical, FRAGMENT}), \
                patch.object(service, '_run', native_show), \
                patch.object(identity, 'verify_systemd') as verify:
            bound = service.discover_existing_gateway_service(ROOT, deadline=10**10)
        self.assertIsNotNone(bound)
        self.assertFalse(bound.running)
        self.assertEqual(bound.start_argv[-2:], ('start', 'hermes-gateway.service'))
        self.assertEqual(len(calls), 3)
        self.assertFalse(any(UNIT in call for call in calls))
        verify.assert_called_once()


if __name__ == '__main__':
    unittest.main(verbosity=2)
