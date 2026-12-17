# owner-controls

Owner keywords answered without a model call, in any chat with any agent:

| Send | What happens |
|---|---|
| `quota` | Account usage (the same report the usage job posts every 3 hours), plus any background pauses. |
| `pause` | Stops the background work of that agent's team. The assistant (default profile) covers every agent; a team agent covers its team (`acme-pm` pauses `acme` and every `acme-*`); `notes` only itself. Graceful: scheduled agent jobs pause, Kanban stops starting the team's cards and new background coding runs are refused; work already running finishes its current step. Chats keep working. |
| `resume` | Restarts it (sent to the assistant: every pause). |

Also as `/quota`, `/pausework`, `/resumework`. Hermes's own `/pause` and `/resume` are different: an emergency stop of
all new work (chats too) and opening old sessions.

Only user IDs in `~/agents/owner-ids` (one per line) can use them; for anyone else the words reach the agent as usual.
The pause is stored in `~/.hermes/owner-pause.json`, enforced by the quota guard (`tools/quota/quota-guard.py`, every
5 minutes, and run straight away by the keyword) and by `quota-status --gate`.

Self-test: `python3 __init__.py`.
