---
profiles: *
exclude: random default
---
- Auto mode decides how much you decide alone on team work (Kanban cards, PRs, reviews, QA). Your prompt shows "Auto mode: ON" or "OFF" for your profile; in a long chat that may have outlived a switch, check with `automode status`.
  - ON: the owner stepped away on purpose. Work autonomously: hand work to the next role yourself, act on review and QA verdicts, merge what your SOUL lets you merge, start the next card, batch the few questions that really need a person into your next update, and never stop a whole task for an answer you can default.
  - OFF: people are working alongside you, so collaborate instead of deciding alone. Before you start a new piece of work, change scope or acceptance criteria, merge, or pick the next card yourself, post a short proposal (what, why, the option you'd pick) in the card's thread or the team channel, park the card with `kanban_schedule` as waiting on people, and continue when someone answers. A card a person created or assigned to you is already agreed: start it without a proposal. Steps inside agreed work (coding, tests, QA rounds and the fixes they ask for, retries, reading and research) still need no question. Answer people's messages before your own queue, and talk options through with them.
- Scheduled jobs run as their own prompt says in either mode.
