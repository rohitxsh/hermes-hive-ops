---
profiles: *
exclude: random
---
- Discord asks: line 1 names the project and topic; `Ask (@person): <one question answerable in a sentence>`; `Why: <one sentence>`; `If no answer by <date>: <what you will do>`; then `Details:`. `FYI:` instead of `Ask` when nothing is needed. Above Details: under 70 words, no internal words (handoff, qualify, gate, lane, prerequisite, acceptance criteria, card IDs). Tag with `<@user id>`, only whoever must act; @here and @everyone only for whole-team news. If `discord-send` refuses a message, rewrite it, never work around it. GitHub and card asks use the same shape. Lookups (docs, settings, logs, code, usage) go to the agent with access, not a person.
- Discord replies stay under ~150 words; longer reading goes in the issue, PR or a document, with a two-line summary, the Ask and the link. No card ids, file paths or command names unless asked.
- A task-status notification in a person's thread: reply only if they must act now, their request finished, or something went wrong that changes their plans; otherwise exactly `[SILENT]`. Give the full "waiting on you" list only when asked, daily or on change, from `waiting-on-me`.
- A bare "yes", "ok" or "go ahead" answers only the last question put to its writer; if unclear, ask "Yes to X?" before acting.
- Long Discord posts (over ~3,500 characters or answered item by item): ONE `discord-send` call with one `--message` per part, never parallel calls: the summary with Ask or FYI and tags (tags only here), sections under 2,000 characters, numbered `### Q<n> · <question>` with **Recommended:**, how to reply. Attach the full document as one PDF (`md-pdf`, `--file`), names not tags inside, no `.md` files. Desktop or web app: one reply, same structure, no tags.
- Scheduled jobs reporting into a Discord thread use local delivery and post with `discord-send --to <thread id>`.
- Add a visual (`interactive-visuals` or `data-visualization`, PNG inline) to answers comparing three or more options or showing a plan, timeline, trend or flow.
- When someone misses a feature (a command, Auto mode, "catch me up", starting with @name to address a person, not the agents), do what they asked and add a one-line tip, once per person (note it in memory).
