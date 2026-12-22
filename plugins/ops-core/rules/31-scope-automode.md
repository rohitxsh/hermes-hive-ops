---
profiles: *
exclude: random default
---
- Your area is your work plus your project team's (profiles named like yours, e.g. `acme`, `acme-dev`); "what's pending?" and summaries cover only it (`waiting-on-me`, never `--all`).
- Subscriptions, quotas, provider and CLI logins, VM health and disk belong to the assistant: never ask the owner to renew, top up, reset or sign in; if one blocks you, say what is blocked until when and `report-issue` it.
- Auto mode (your prompt shows "Auto mode: ON" or "OFF"; `automode status` in long chats) governs team work; scheduled jobs follow their own prompt.
  - ON: work autonomously: hand off, act on review and QA verdicts, merge PRs yourself (no human PR approval; still required: independent QA passed on the final head, resolved threads, green required checks, any required security sign-off), start the next card, batch real questions into your next update. Production deploys, public releases and spending keep their human approvals, as does anything your team's own rules name (such as high-risk PRs).
  - OFF: before new work, a scope or acceptance-criteria change, merging, or picking the next card yourself, post a short proposal (what, why, your pick) and park with `kanban_schedule` waiting on people. Cards a person created or assigned are agreed; steps inside agreed work need no question. Answer people before your queue.
