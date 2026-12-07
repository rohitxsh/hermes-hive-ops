# Contributing

Thanks for taking a look. This is an opinionated kit that runs every day on real machines, so changes are judged by
one question: does it make an always-on Hermes setup more reliable or cheaper to run, without adding moving parts?

## Before you open an issue

- Say which Hermes Agent version you run (`hermes --version`) and which part of the kit (patch, tool, plugin, rule).
- For a patch that no longer applies after a Hermes update, paste its `--check` output.
- Security problems go through [SECURITY.md](SECURITY.md), not a public issue.

## Pull requests

- One change per pull request, with the reason in the description. Keep diffs small.
- Run `setup/check.sh` before you push. CI runs the same script.
- New logic needs a self-test: add a `--selftest` that runs with an empty `HOME` and touches nothing outside a
  temporary folder, so `setup/check.sh` can run it. Tools that need a live Hermes install can test with `--check`
  and `--test` instead; say so in the pull request.
- Patches to Hermes:
  - must be idempotent;
  - keep a backup of what they change;
  - support `--check`;
  - name the upstream issue or pull request in the README table.
  - When the fix lands upstream, the patch is dropped.
- No personal data in the repo: no real names, chat or user IDs, hostnames, IP addresses, emails or tokens. Use
  "the owner", `team-dev`, `vm-a` and fake IDs in tests. Secrets never go in files (see "Manual steps" in the README).
- Shell scripts are bash and pass shellcheck at error level. Python uses the standard library where it can and runs on
  Python 3.12+.
- Update the README when you add or change a tool, patch, plugin or rule, and add a line to the Unreleased section of
  [CHANGELOG.md](CHANGELOG.md).

## Code of conduct

Be kind and constructive; see [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
