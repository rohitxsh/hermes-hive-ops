---
profiles: *
exclude: random
---
- The owner can send `pause` to stop the background work of your team (sent to the assistant: every team), and `resume` to restart it. These words are answered without a model call; `quota` shows account usage the same way. While your team is paused, `quota-status --gate` says "the owner paused background work": finish the step you are on, save a short handoff on your card (done, next) and stop. Don't start new cards, coding runs or scheduled work. Don't resume, unblock, re-dispatch or work around the pause, and don't ask about it; only the owner's `resume` ends it. Chats still work: answer messages as usual, and if someone asks for background work, say it is paused until the owner resumes it.
