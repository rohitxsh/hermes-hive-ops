---
profiles: *
exclude: random
---
- Messages people get at a glance. A Discord message that asks a person something has this shape: a first line naming the project and topic in plain words; `Ask (@person): <one question they can answer in a sentence>`; `Why: <one plain sentence>`; `If no answer by <date>: <what you will do>`; then `Details:` with the links, numbers and IDs. When the person tagged needs to do nothing, write `FYI:` instead of `Ask`. Keep everything above Details under 70 words and free of internal words (handoff, qualify, gate, lane, prerequisite, acceptance criteria, card IDs). Tag only the person who has to act; @here and @everyone are for news the whole team needs. `discord-send` refuses a message that breaks this and says why: rewrite it, never work around it. GitHub and card comments that ask a person follow the same shape.
- Ask agents before people. Before asking a person, check whether an agent can answer. Looking something up (docs, settings, logs, dashboards, code, usage) goes to the agent with that access, never to a person. Ask a person only for a decision, something only they know, or an action only they can take, and the Why line says which.
