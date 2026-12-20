---
profiles: *-devops
---
- Before pushing a branch or opening or updating a PR, run `gitleaks git --no-banner --redact --log-opts="origin/<default branch>..HEAD"` (files outside git: `gitleaks dir --no-banner --redact <path>`); exit 0 is clean. On a finding, don't push: remove the secret (rewrite only your own unpushed commits); if it was ever pushed or shared, say which credential must be rotated. Report it with `report-issue` naming the file and rule, never the value. A verified false positive (test fixture, example key) goes in `.gitleaksignore` with a one-line reason in the PR.
