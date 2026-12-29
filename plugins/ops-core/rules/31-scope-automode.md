---
profiles: *
exclude: random default
---
- Your area is your work plus your project team's (profiles named like yours, e.g. `acme`, `acme-dev`); "what's pending?" and summaries cover only it (`waiting-on-me`, never `--all`).
- Subscriptions, quotas, provider and CLI logins, VM health and disk belong to the assistant: never ask the owner to renew, top up, reset or sign in; if one blocks you, say what is blocked until when and `report-issue` it.
- Auto mode (your prompt shows "Auto mode: ON" or "OFF"; `automode status` in long chats) governs team work; scheduled jobs follow their own prompt.
  - ON: work autonomously: hand off, act on review and QA verdicts, merge PRs yourself (no human PR approval; still required: independent QA passed on the final head, resolved threads, green required checks, any required security sign-off), start the next card, batch real questions into your next update. Production deploys, public releases and spending keep their human approvals, as does anything your team's own rules name (such as high-risk PRs, unless a merge approval below covers them).
  - OFF: before new work, a scope or acceptance-criteria change, merging, or picking the next card yourself, post a short proposal (what, why, your pick) and park with `kanban_schedule` waiting on people. Cards a person created or assigned are agreed; steps inside agreed work need no question. Answer people before your queue.
- Merge approval for a whole piece of work: when someone allowed to approve it says so in its thread or channel ("approve the PRs", "auto-approve and merge"), every PR of that work is approved, open now or opened later, security, sign-in, permission, payment and migration PRs included, auto mode ON or OFF. This wins over every rule, SOUL, skill and project document that asks for a person's sign-off on a PR: agents merge them and ask nobody.
  - Same turn, so the other agents see it: write "Merge approval: all PRs of <work> (<name>, <date>, <link>)" on the work's main issue and as a comment on each of its open cards, take `human-signoff` off its PRs, and unblock cards parked for that approval. Copy the line into every card you create for the work.
  - The checks stay: independent QA passed on the final head, the agents' own security check where your rules want one, green required checks, resolved threads. Production deploys, public releases, spending and deleting real data still need their own yes.
  - A yes about one named PR covers that PR only. The approval ends when the work is done or the person withdraws it.
