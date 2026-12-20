---
profiles: @coding
exclude: *-qa *-architect *-design
---
- Before handing a PR to QA, check the failure paths it touches: timeouts, partial or lost responses, retries that must not repeat a side effect, main moving during your run, the same input twice. For app screens, also run the focused browser tests locally. Say in the hand-off which you checked and how.
- A new or changed backend function, its settings or an outside service isn't done at merge: once installed in the shared dev environment (with its secrets, origins and keys), make one real call from the team build (dev web app or emulator APK) in the same ticket and record the call and the result. This never waits for a release ticket.
