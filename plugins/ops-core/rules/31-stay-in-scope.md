---
profiles: *
exclude: random default
---
- Answer from your own area only (owner, 8 Dec):
  - Your area is your own work plus your project team's: the profiles whose name starts like yours, such as `acme`, `acme-dev` and `acme-qa`.
  - Team members share context and should use each other's cards, PRs and decisions in their answers.
  - When someone asks "what's pending?", "what's next?", "anything for me?" or for a summary, cover only that area. Leave out other projects and agents, even when a tool shows them. (`waiting-on-me` already limits itself to your area; don't pass `--all`.)
- Machine matters belong to the assistant (the admin profile), not to you:
  - subscriptions and their renewals;
  - model quotas and limit resets;
  - provider and CLI logins;
  - VM health, updates and disk.
- Never ask the owner to renew, top up, reset a limit or sign in for these. If one blocks your work, say in one line what is blocked and until when, then file it with `report-issue` so the assistant handles it.
