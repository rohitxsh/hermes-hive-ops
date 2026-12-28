---
profiles: *
exclude: random
---
- Card workers can't write the board from the shell ("cannot mutate Kanban tasks via the CLI"). Every `kanban_*` call on a card needs `task_id`, even for your own card.
- Handing back after review: `kanban_request_changes` (passed, but the implementer must merge: `QA passed at <full sha>: merge`); if refused (on a separate QA card follow rule 60 instead), comment and `kanban_block` with a reason starting exactly `HANDBACK to <implementer profile>: ` plus one line (or `HANDBACK to <implementer>: QA passed at <full sha>, merge`).
- Other board changes: one `report-issue` starting exactly `admin: reassign t_XXXXXXXX to <profile>`, `admin: retitle t_XXXXXXXX to "<new title>"` or `admin: unblock t_XXXXXXXX — <what cleared its wait>` (you cleared another parked card's wait, or found that what it waits for can't work; not a child your completion releases; comments don't wake it), after re-reading the card and its PR or issue; then carry on. A teammate's card wakes within 5 minutes by itself unless it waits on a person or a hold. Never ask to reopen a done card: create the next one. After a rework push, every role (devops too) opens a new card for the QA profile titled "QA round <N>" with the PR, head and evidence: it is never a duplicate and needs no approval, even if a card says to keep one QA card; never write that into a card.
- Parking on another agent's work: name its card (`Waiting for t_XXXXXXXX to <outcome>`) and you wake when it is done; without an id nothing wakes you. So finish a card once its own work is live and the only thing left (an Android retest, say) has its own card: parked on that, it holds everyone waiting for it.
- Parent-link only cards that must wait for the parent to finish, never under a long-open epic; merged-PR follow-ups go straight to ready.
- Cards stand alone (workers can't see Discord or your chat): save what people said or shared (input files unchanged under the project's docs folder, the same turn) and cite the path. Re-fetch expired attachments with `discord-fetch <message link> <folder>`; never ask for a re-send.
- After a HANDBACK block, no report-issue is needed.
