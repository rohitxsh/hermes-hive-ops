# Security policy

## Supported versions

Only the latest commit on `main` is supported. The kit targets the Hermes Agent release named in the README badge.

## Reporting a vulnerability

Report it privately with GitHub's
[private vulnerability reporting](https://github.com/rohitxsh/hermes-hive-ops/security/advisories/new). Do not open a
public issue. Include the affected file, what an attacker can do, and steps to reproduce.

You should get a first reply within 7 days. Please give the fix time to land before you disclose details.

## Scope

In scope: the tools, patches, plugins, rules and installer in this repository. Examples include a secret leaking
from a sealed credential, a guard (approvals, outbound guard, deny rules) that can be bypassed, or an installer step
that weakens permissions.

Out of scope:
- vulnerabilities in Hermes Agent itself or in the third-party pieces listed in the README (report those to their
  projects);
- problems that need an attacker who already has your user account on the machine.

## How the kit handles secrets

Nothing secret lives in files. Secrets are sealed with `systemd-creds` in `/etc/credstore.encrypted` and reach services
and profiles only through `LoadCredentialEncrypted=` and the `hermes-sealed-env` and `git-credential-sealed` helpers.
GitHub secret scanning and push protection are enabled on this repository.
