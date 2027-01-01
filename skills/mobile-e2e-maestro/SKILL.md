---
name: mobile-e2e-maestro
description: Use to test a real Android app build end to end (installed APK, sign-up/login and other user journeys) on the VM's headless emulator with Maestro flows, and to collect screenshots and JUnit results as QA evidence.
version: 0.1.0
author: Rohit Shrivastava (rohitxsh), Hermes Agent
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [android, e2e, maestro, emulator, qa, flutter, mobile]
    related_skills: [accessibility-review, flutter-add-integration-test, app-store-release]
---

# Mobile end-to-end tests (Maestro)

Tools on this VM: `android-emulator up|down|status` (a headless Android 14 phone, AVD `agents_api34`), `adb`, and
`maestro` (open source). One emulator runs on this VM at a time, shared or private.
Start every run through the lock: `android-emulator lock -- heavy-slot -- <your script>` (detached if it can wait long).
It waits for its turn and lets go by itself. The lock is the reservation: never agree on time windows, ask other agents to
keep clear or make cards for it. `android-emulator status` names the holder. Without a script, `up` takes the lock until the
phone stops, so always `android-emulator down` when you finish, even after a failure.

## 1. Write flows in the repo

Keep flows in `.maestro/` next to the app, one journey per file, plus small sub-flows for repeated steps:

```yaml
appId: com.example.app            # the build's applicationId
env:
  EMAIL: ${EMAIL}
---
- launchApp: { clearState: true }
- tapOn: { id: "signin_email" }
- inputText: ${EMAIL}
- tapOn: "Send code"
- runFlow: subflows/enter-otp.yaml
- assertVisible: "Welcome"
- takeScreenshot: after-login
```

- Select by stable ids. In Flutter, give important widgets `Semantics(identifier: 'signin_email', ...)` (or a
  `Key` the app maps to it) so Maestro and screen readers both find them; this overlaps with accessibility work.
- Email codes: use the local stack's test mailbox or a dedicated test account; fetch the code with Maestro's
  `runScript` (JavaScript with `http.get`) from the mailbox API. Never use a real person's account or inbox.
- Cover the acceptance criteria literally: the happy path, a wrong code, an expired code, sign-out, and restart with
  the session restored (`stopApp` then `launchApp` without `clearState`).

## 2. Run

```bash
android-emulator up                                   # boots in about 1-3 minutes
adb install -r path/to/app.apk                        # the exact build under test
EMAIL=qa+run1@example.test maestro test .maestro/ --format junit --output maestro-report.xml
android-emulator down
```

Point the app at the local stack or the dev environment only, never production. If the emulator doesn't boot,
read the log path it prints and report it; don't retry in a loop.

### Offline and reconnect journeys

1. Start with a verified synthetic session and the relevant screen already loaded. For timed recovery, run a short drop as a control and a drop long enough to enter the timeout or session-renewal path. Record the actual timings: a short-drop pass cannot clear the longer path.
2. Probe the same test backend from the emulator before, during and after the drop, outside the app and without credentials. Check reachable → unreachable → reachable: a host-side probe or the emulator's connection icon cannot rule out a device-side network failure. Tell the difference between a restored connection with no app request and one where the app did send a request but did not recover.
3. Observe the first reconnect without tapping, switching apps or restarting; those can trigger a separate recovery path and hide a missing automatic wake. For an unsent edit, check that the draft is retained, Save becomes usable and no write is sent until the person acts. If an offline launch is in scope, separately open offline, stop the app, restore connectivity and reopen without clearing data. Verify the expected screen before trying any manual recovery.

**Case notes:** [Device-side reachability, short disconnects and Flutter selectors](references/android-connectivity.md). [Private AVD first-boot budget and cleanup](references/private-avd-startup.md).

## 3. Evidence

Attach the JUnit report, the screenshots (`~/.maestro/tests/<run>/` or `takeScreenshot` names) and the exact APK
name/commit to the QA comment. Label debug and published APK results separately. Report the actual product assertion,
not just runner success: a diagnostic can reach its final step while the app stays stuck. A flow that only passes on
retry is a finding (flaky), not a pass.
