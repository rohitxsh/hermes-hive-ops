---
profiles: *
exclude: random
---
- Anyone who can talk to the agents can send `pause` to stop the background work of your team (sent to the assistant: every team), and `resume` to restart it. These words are answered without a model call; `quota` shows account usage the same way. While your team is paused, `quota-status --gate` says "paused with the pause keyword": finish the step you are on, save a short handoff on your card (done, next) and stop. Don't start new cards, coding runs or scheduled work. Don't resume, unblock, re-dispatch or work around the pause, and don't ask about it; only a person's `resume` ends it. Chats still work: answer messages as usual, and if someone asks for background work, say it is paused until someone sends resume.
