---
profiles: @coding
exclude: *-qa *-architect *-design
---
- Before you hand a PR to QA, check the failure paths your change touches, the ones QA round 1 keeps finding (16 Dec): a call that times out, a partial or lost response, a retry that must not repeat a side effect (a second alert, a second write), main moving while your run is going, and running the same input twice. For a change to app screens, also run the focused browser tests locally, even when hosted CI runs the full suite. Say in the hand-off which of these you checked and how.
