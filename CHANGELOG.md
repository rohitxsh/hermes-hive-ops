# Changelog

Notable changes. The full history is in the git log. Versions follow [semantic versioning](https://semver.org/):
a major version widens what the kit is for or needs a manual step from you, a minor version adds tools, patches or rules, and a
patch version only fixes them.

## 3.1.0 — 2026-12-30

- `github-activity add OWNER/REPO CHANNEL_ID PREFIX` gives a project its three activity threads. The CI feed finds new repositories under `~/work` by itself, and the self-check names projects without threads.
- `github-activity`, `github-activity ci` and `kanban-feed` can send each project's news to its own thread.
- `github-activity ci`: posts every pipeline's start and result to a Discord thread or channel: GitHub Actions on any runner, other services' checks on named branches, and checks run on the machine. With `"ci_feed": true`, `attention` no longer posts CI failures to `#assistant`. Setup in `docs/discord.md`.
- `local-supabase start`: when another stack holds the machine's only slot, the message says it is a queue and how to wait longer, so agents wait instead of reporting a fault.
- `workspace-clean`: also stops forgotten headless test browsers that Flutter started, once they are over 24 hours old and no card, test, coding run or debugger uses them. Preview with `python3 workspace-clean.py --flutter-browsers-only --dry-run`.
- `kanban-reschedule-apply.py`: re-parking a scheduled card with a new reason also updates its wake-up time. Before, a card moved from a date to an event still woke on the old date. Run the patch again; it upgrades an installed copy.
- `kanban-doctor`: a card that first waits for a named pull request to merge, with the review already requested, is no longer reported as waiting for a go-ahead nobody asked for.
- `inbox` shows the whole question, its reason and the issue link. It kept only the first sentence of a wait reason, so people saw the topic without the question.
- Rule 60: a fault seen again on an open issue gets a fix card when nobody is working on it; a comment alone starts nobody.
- Rule 59: the one retry within 12 hours also applies after a monthly quota reset, not only after a raised limit.

## 3.0.0 — 2026-12-30

- `docs/discord.md` explains how to talk to an agent in a voice channel (Hermes's own `/voice join`) and lists the bot permissions it needs. The kit no longer installs or enables the `hermes-talk` plugin; an installed copy stays as it is.
- Tested on Hermes Agent v1.1.2, which the patches now require. `smart-unattended-apply.py` no longer changes how the approval guardian's answer is read: Hermes does that itself since v1.1.2, more strictly (an approval with a condition is not an approval). `guardian-filter-retry-apply.py` uses the same reader.
- `board-sync`: a short loss of the connection to GitHub is retried instead of failing the run.
- `attention`: "waiting for Acme #48" is an issue, not a person; a card that names the coding run it waits for is no longer woken early by an unrelated failed run.
- Self-check: every local Supabase test stack is checked for being forgotten, and one used by a running card is left out for up to 12 hours.
- `kanban-timed-park-apply.py`: also replaces a timed park when an operator re-parked the card with a new reason but the same timer.
- `attention`: "waiting for Android", "Google", "Chrome" or a month is no longer taken for a person's name. `efficiency` counts a skill as reloaded only when the same file is read again.
- `workspace-clean` also removes Android emulator disks that nothing used for two days in parked cards, and worktrees in `*-worktrees/` folders whose pull request is merged and that have no uncommitted files.
- The self-check reports outdated plugins on Saturdays only. Plugin versions move almost daily, and every report cost an agent run.
- `private-docs-sync --link` works for PDFs and other binary files, and no longer links an outdated version.
- `attention`: "PR #N" on a card now means the repository of that card's project (`waiting_issue_repos` in its config), so with two projects on one board a merge wakes the second project's cards too.
- `inbox`: a machine issue whose note says no human decision, action or input is needed no longer shows as waiting on the owner.
- New guides: `docs/discord.md` (bot, channel layout, access, and the GitHub activity, board activity and personal inbox posts), `docs/github.md` (the agents' own account and tokens, protecting `main`, the GitHub board, approvals, the cost of checks), `docs/models-and-quota.md` and `docs/optional-services.md` (search, feeds, page watches, tracing, documents, browser, passwords, backups). New template: `setup/examples/project-rules.md`.
- Patch `kanban-schedule-reason-apply.py`: a parked card needs a reason of at least 15 characters. The old list of filler words let "x" through, and nothing would have woken that card.
- Rule 59: after a limit or budget is raised, agents retry once within 12 hours (providers update slowly) before they wait for the monthly reset.
- New tool `local-checks`: when a private repository has used up its free GitHub Actions minutes, it runs a pull request's own checks on this machine, merged into the base branch, and posts the result with a screenshot on the pull request. It refuses while GitHub can start the checks, and it never replaces a check that ran and failed. Let your project rules say whether agents may merge on its result.
- New guides: `docs/admin-assistant.md` (the agent that administers the machine and the other agents: how it works, setup, risks) and `docs/agent-profiles.md` (which other agents to run, how a project team hands work on). Role texts, an admin skill, a handoff template and the team's scheduled jobs to copy are in `setup/examples/admin-assistant/` and `setup/examples/roles/`.
- `install.sh` links `bloat-report`, `soul-learn`, `day-summary`, `discord-fetch` and `pr-model`, and the jobs step creates the weekly agent-setup review. Rules already told agents to use them, but a new install had neither the commands nor the job.
- `setup/check.sh` fails when a rule, job or skill names a kit command that `install.sh` doesn't link, or when a document links to a file that isn't there. README and issue-handler references to merged or renumbered rules are corrected.
- A new install passes its own self-check: the check itself makes Hermes's databases private, and a missing backup is reported only once the first night has passed.
- `install.sh --steps config` keeps the `approvals.deny` patterns and enabled plugins you added to a profile. A second run replaced both lists, so a command block added for one profile was lost without a word.
- Rule 31: "approve the PRs" in a work thread approves every PR of that work, open or opened later, security ones included, with auto mode on or off. QA, checks and the agents' own security review still apply; production deploys keep their own approval. The `claude-code-tickets` skill checks this before asking a person.
- Rule 60: an implementer's own review before QA is limited to two rework runs.
- `attention` wakes a parked card once when the card it waits for has merged its change and then parked on something else. Before, a check waited for a card that stayed open for a later step.
- `kanban-doctor orphan-waits` also lists cards that wait for a go-ahead nobody was asked for, so the question reaches a person. The self-check reports them.
- The weekly agent-setup review closes old cards whose outcome already happened.
- `bloat-report --board` without `--repo` also checks SOUL sizes, as rule 05 says. `kanban-stats` is linked, and `memory-learn` gets `OWNER_CHAT_USER_ID` from the settings, which nothing read before.
- `local-supabase`: an unrelated container that ended between listing and inspecting no longer fails the ownership or port check (exit 5 or 6). With short-lived containers around, the old check failed 23 of 67 times, and a 49-minute test run was lost to it.
- Compaction: the overlay no longer caps every model at 200,000 tokens, so the Hermes default applies (half of a 1M window, three quarters of a smaller one). Where rules and tools fill about 100,000 tokens, the cap left little room and one card compacted 24 times in two hours. On a VM that already has the cap, delete `threshold_tokens` under `compression` in each profile's `config.yaml`.
- Rule 59: before parking for more than a day on a quota, storage allowance or date that holds up other cards, look for a route that doesn't need it.
- `attention`: when two parked cards wait for each other, the one that parked first is woken after 3 minutes. A reviewer had asked for a branch refresh in a comment only, which wakes nobody.
- `quota-guard`: compares the live `kanban.dispatch_profiles` with the list it last wrote and restores it within 5 minutes. A config save had dropped 11 profiles, and their cards waited until someone noticed.
- Self-check: reports follow-ups that agents set for themselves and left open more than 3 days past the due date.
- `heavy-slot`: a `--quick` run over the 5-minute limit carries on as a normal run when nobody is waiting and it does not run beside a long one. 14 runs were stopped there in one day, mostly with an empty queue, and had to start again.
- Rule 53: a Codex run that ends in seconds with no command and no reason is an empty answer, retried once and then run on Claude Code, instead of being handled as a refusal.
- Rule 85: an architect's decision that unblocks work ends in a route that can be built now, or in a dated card for whoever clears the hold; new personal data comes only after options that store nothing.
- Rule 59: whoever finishes with shared test data wakes the next card that waits for it.
- Rule 60: a mistyped commit ID in a QA handoff no longer stops the review when the PR's head matches the implementer's recorded push.
- `heavy-slot`: a listed card also goes first when its test runs from a `~/work/tmp/<card>-...` copy.
- `heavy-slot`: a quick check that needs no local Supabase runs beside a long run with 3.2 GB of memory free instead of 4.2 GB, and passes Supabase checks that wait for memory. Ten small app tests had waited 12 minutes at 4.1 GB free with an idle CPU.
- `workspace-clean`: also removes `~/.hermes/kanban.db.bak*` copies older than 7 days.
- `local-supabase`: its test uses the stand-in CLI even when the real one is on `PATH`.
- Rules 05 and 60: after five QA rounds the machine's assistant may approve one more, once per PR, when a single small agreed fix inside the acceptance criteria is left. Everything else still goes to the human owner.
- Rule 60: QA wakes the implementer's card when it withdraws a finding. An edited verdict woke nobody, and a coding run went on fixing something that was not broken.

## 2.5.0 — 2026-12-27

- `coding-run`: Codex CLI runs can continue on the sealed OpenAI API key once neither subscription can start a run. Off unless `~/agents/quota-caps.json` has `"codex_api_fallback": true`. The ChatGPT login stays untouched, commands inside the run can't see the key, and the run's summary says what paid for it.
- `heavy-slot --quick`: a quick check that needs no local Supabase no longer waits behind quick ones that do, while another run holds the database stack; it takes the free slot beside the long run.
- Every script in the kit is now stored as executable, `setup/check.sh` fails when one is not, and the self-check reports a command in `~/.local/bin` that can't run. An install had copied `coding-run` without the setting, and coding runs could not start for almost two hours.
- `test-first` skill: a section on trimming tests without losing behavior: map each removed assertion to a kept test, prove a transition from its starting state, and search for a test's name before renaming it.
- `heavy-slot` refuses a command that one of its own parent processes already holds the slot for, and `coding-run --heavy` no longer adds a second slot around `env NAME=value heavy-slot ...`. Such a run waited on itself and held up every other test until someone stopped it.
- `workspace-clean`: once a night it deletes local branches whose GitHub PR is merged, if the PR holds all their commits and no worktree uses them. One checkout had 512 branches, and agents may not force-delete them. Deleted names and commits go to `~/.local/state/branches-removed.log`.
- `heavy-slot`: a command stopped at the quick limit queues as a normal run the next time the same folder starts it with `--quick`. In four days 82 runs were stopped there, many of them the same command again.
- `attention`: green checks no longer wake a card that waits for another open card first, such as its QA card. A failed check still does. 39 of 138 such wakes in two days only parked again.
- `issue-digest`: a wake request whose card resumed after the last digest run no longer starts the issue handler.
- Rule 59: how to call `kanban_schedule`, when a shared slot is free for the next card, and completing a card whose remaining gap belongs to another card.
- `coding-run/claude-credential-guard.py` (new): a Claude Code hook that refuses shell commands naming Claude Code's own sign-in file, after a coding run opened it to look up an expiry date. `--install` adds the hook and matching read denies to `~/.claude/settings.json` and keeps everything else; `setup/install.sh --steps tools` runs it. It stops accidents, not code that wants the file.
- `heavy-slot`: a stopped run that uses Supabase gets SIGINT and up to 60 s first, so its script can remove its own database stack. A test stack that a run still leaves behind is removed, unless a fixture script is running.
- `local-supabase start` waits for its fixed ports and names the program that holds one, instead of failing halfway.
- `attention`: a card with two separate "Waiting for" card clauses wakes when the first one finishes. It slept until both were done.
- `workspace-clean` trims the Dart analyzer's cache: entries unused for 7 days (`WORKSPACE_DART_DAYS`). It had grown to 5 GB in four weeks.
- `outbound-guard`: `+9199999` test phone numbers no longer count as Aadhaar numbers.
- `discord-fetch --help` and `report-issue --help` print the help and exit 0; agents saw an error.
- `kanban-doctor provider-retries` also resumes cards that only a restart stopped, at most once a day per card. Hermes treats three workers lost at once as one systemic failure and blocks each card at its first loss.
- Self-check: a scheduled job counts as failing from two failed runs in a row. The issue digest already reports the first one.
- Rule 15: scratch folders go to `~/work/tmp` and are left to the cleanup job; deleting under `~/.hermes` is refused.
- `kanban-github`: a follow-up card in triage that nobody has picked shows as Backlog instead of Blocked. This matters with Hermes's own `kanban.auto_decompose: false`, where such cards wait for a person or a PM job to run `hermes kanban decompose ID`.
- Rule 89: a scored check that can no longer reach its pass mark goes to a decision, not to another run.
- Rule 15 names the everyday replacements for inline scripts and `git branch -D`, which unattended runs refuse. The checks are unchanged.
- `kanban-github`: its map file is written to disk before it replaces the old one, so a power cut can no longer leave it empty. Add `~/agents/kanban-github/map.json` to `~/agents/backup-extras.txt`: the nightly backup did not hold it. A failed board field update is retried.
- `coding-run start`: Mythos runs go one at a time by themselves and wait in the queue. `coding-run exec` refuses a coding `claude -p`: agents had wrapped it in their own `flock`, so two runs could not write files or run tests.
- `heavy-slot`: a quick check runs beside a long run from 4.2 GB of free memory, not 5 GB. An hour-long phone test left 4.5 GB and held up 25 quick checks.
- `heavy-slot`: a run that waited long and then took under five minutes is told to use `--quick` next time. In three days 99 such runs had waited 111 hours.
- `heavy-slot`: a test that a Claude Code or Codex run is waiting for queues with the priority runs. Two such runs sat three hours behind other work, each holding a coding slot, and one also a lock that a third run needed.
- `coding-run list` and `coding-run log NAME`: agents kept trying them.
- `ghx`: `GH_REPO` works as documented, a default repository can be set in `~/agents/ghx-default-repo`, and `--limit` means `--last`.
- Rule 15: `session_search` finds only your own sessions.
- `heavy-slot`: when a machine runs out of memory, the test run is stopped first, not the scheduled jobs and card workers. `coding-run`: a test stopped for lack of memory fails alone instead of ending the whole coding run.
- `issue-digest`: a note about an earlier occurrence no longer hides the same problem when it returns weeks later.
- `quota-status --gate --codex-cli`: also pauses on the shared account's recorded refusal, not only on the profile's own.
- `inbox`: a group of questions without any link no longer crashes the digest, and a note that opens with "no person needed" isn't listed as a question.
- Self-check: a job that `automode off` paused on purpose isn't reported. `install-devtools.sh` lists ImageMagick with the base tools.
- New patch `vision-shrunk-hint-apply.py`: when a tall or wide picture was shrunk too far to read, the vision tool tells the agent to look again piece by piece.
- `attention pr-resume`: a parked card whose wait names an `admin: unblock` request as its wake is woken by that request even when the text also says something is on hold.
- Rule 79: an agent that finds a teammate's parked card is waiting for something that can't work, such as a broken run, now wakes that card instead of only commenting.
- `automode status`: asked for the default profile, it also names the profiles where auto mode is on, so its OFF is not taken for the whole machine.
- `md-pdf`: redesigned pages (page numbers, bookmarks, a contents box in long documents, coloured callouts, right-aligned number columns), ` ```mermaid ` and ` ```infographic ` (AntV Infographic) blocks drawn offline, and `-o name.png` for a chat picture. `md-pdf --templates` says which infographic suits what. Message rule: up to four visuals in one answer when each shows something different.
- Self-check: a `keeps: <text>` line in a plugin's `LOCAL-EDITS` note is verified, so a deploy that overwrites a deliberate local change is noticed.
- `attention`: a card parked on several coding runs wakes as each one finishes, not only when all are done.
- `local-supabase code` reads 8-digit sign-in codes as well as 6-digit ones.
- Kanban patch: a filler reason such as "placeholder" is refused when a card is parked; nothing would ever wake that card.
- `outbound-guard`: five three-digit issue numbers in a read-only `gh` loop no longer count as a card number.
- Rule 15: private GitHub images are downloaded before they are looked at; the vision tools can't open their links.
- `attention`: a card whose PR is merged but which Hermes won't close, because the repository has no required checks, gets a local-only completion contract and wakes by itself.
- `local-supabase start` waits up to 7 minutes for another stack to stop or for memory, instead of failing at once. A long test could lose its turn to a short one.
- `heavy-slot`: two runs that name Supabase never run at once; they share local project names, and one stopped the other's database.
- `heavy-slot --quick`: further quick checks from one folder let other cards' checks go in between, so a test file split into many quick runs no longer holds up everyone else.
- `heavy-slot`: a card listed as `<id> first` goes ahead of every other run, long or quick, for the one card a chain of others waits for. A run that is already waiting moves up too.
- `coding-run start`: when every coding slot is taken, the run queues and starts by itself, first come, first served. It used to be refused, and parked cards kept losing their place.
- `attention`: a card parked on one run also wakes when another detached run from its own workspace fails. A failed release check went unread for an hour because its card named a different run.
- Tested on Hermes Agent v1.1.0; every local patch applies unchanged.
- `heavy-slot`: a long run that has waited 15 minutes goes before further quick checks; a steady stream of quick checks could keep every long run out.
- `workspace-clean`: removes old browser-test temp folders, and a stray `adb` or `Xvfb` server no longer keeps a finished card's folder.
- `hermes-restart-idle --force`: always pauses new cards while it waits, also when a long chat turn is running.
- `patches/update-hermes.sh`: the restart after an update waits at most 30 minutes, then happens anyway. A gateway left on the old version made new card workers crash.
- `kanban-doctor`: ready cards aren't reported as stuck while dispatch is paused for a gateway restart.
- `kanban-github`: a card note that times out no longer stops the sync; it is sent on the next run.
- Rule 08: agents raise dev and test limits themselves while the worst case stays inside a free allowance, with a hard cap below it.
- `inbox`: `reask_hours` asks people again, by day, about an unanswered question that holds up other work; backlog questions stay in the weekly list.
- `inbox`: `runners` turns an offline self-hosted CI runner into its owner's action item, in a channel (once per outage) and in their inbox, until it is back.
- Rule 89: a finish line. A feature closes when its acceptance criteria work on a real build; later findings that no user would meet go to the backlog, not to new cards or follow-up pull requests.
- Hermes v1.1.0: the compact `kanban_show` patch is ported to its new card reader (it only trims very large reads itself), and the delegation fallback self-test follows the module's new place.
- Disk growth is reported only when three more days like the last one would fill the disk; daily ups and downs no longer raise an alert.
- Self-check: a scheduled report that could not be delivered is listed for 48 hours, with where to find it, not until the job's next run.
- `kanban-github` also carries over a card title changed right after its issue was created.
- `report-issue` refuses a one-word text such as `list`.
- The repository checks also run the tools' regression tests; three had gone stale unnoticed.
- `hermes ops-rules apply` also updates each profile's own copy of the rule files, so an edit to a shared rule no longer leaves stale copies behind.
- `coding-run` leaves the hosted Supabase account token out of every run.
- `local-supabase` starts the Edge Function runtime only when the project enables it and has a function.
- `kanban-github`: a title about a "author card" is no longer mistaken for a board card.
- `inbox`: `recorded_waits` in the config shows an already asked question in someone's full inbox without a new notice.
- `attention`: a PM's `PM NO-GO:` park, or a card waiting for the PM to select it, does not wake on the pull requests it cites; a QA verdict wakes a card only for the pull request its wait names.
- `automode` installs its monitor as a launcher of the shared script, so a later fix reaches every profile.
- `pr-model`: every pull request description says which model, at which effort, wrote it, taken from the run records.
- `attention`: a card parked with "Waiting for <card id> ..." wakes when that card finishes; the id was read as a person's name.
- `attention`: a QA verdict that asks for changes wakes the waiting card also when QA edits its earlier comment instead of posting a new one.
- `kanban-github`: a person's comment or close on an issue also reaches the other cards waiting on a person for that issue, and tells the agent to stop naming whoever was asked first.
- `kanban-github`: assignment changes copied to a card name the person who made them, not the assignee (GitHub lists the assignee as the actor).
- `heavy-slot`: a check that is already waiting moves up when its card is added to `heavy-slot-first`.
- `hermes-restart-idle` no longer pauses the board while it waits for a chat turn that has already run for 15 minutes.
- `heavy-slot --quick`: one short check may run beside a long run while at least 5 GB of memory is free.
- `heavy-slot`: a check that has waited 8 hours joins the priority group, so priority runs can't starve it.
- `heavy-slot`: queued checks wait up to 24 hours instead of 6, and `--full` release checks may run 3 hours instead of 90 minutes.
- Rule 60: QA posts "changes requested" as soon as it knows the PR must change, not after the whole review.
- Rule 15: agents stop their own checks once a verdict or a newer PR head makes them pointless.
- `automode`: the hourly auto mode run skips the model when the team's cards have not changed (`auto-mode-gate.py`, with a look every 4 hours anyway), and keeps a job prompt the owner rewrote.
- `heavy-slot` logs how long each run waited and ran in `~/.local/state/heavy-slot.log`.
- `heavy-slot` refuses to run itself inside itself, which used to wait for its own slot.
- `heavy-slot --quick` puts a check of under 5 minutes ahead of every other run and stops it after 300 s; the log now has exit codes.
- Agents settle more by themselves: `attention pr-resume` wakes a teammate's parked card on an agent's `admin: unblock` report (not past a person or a hold), rule 59 lists what never goes to a person, and `attention asks` lists the week's questions to people for the weekly review.
- `heavy-slot --fresh`: a queued run steps aside when a newer run of the same check from the same checkout is waiting.
- `coding-run --heavy` does not wrap a command that already uses `heavy-slot`.
- Rule 86: only designs and requirements shared in the project's chat, or recorded in its tickets and documents, are a source.
- Self-check: reports a failing `github-activity` feed until its next successful poll.
- The issue digest closes "admin: unblock" requests by itself when the card has already resumed.
- `update-hermes.sh` no longer pins `edge-tts` 7.3.1: the version Hermes installs works.
- Rule 86: a shared design file is saved and split screen by screen into tickets that name its pages, redrawn mockups list their differences, small changes are defined, and QA passes only with the supplied page beside the app screenshot.
- New skill `remove-ai-marks`: removes AI provenance marks, metadata and invisible characters from your own files, with the command-line cleaners of watermarks-remover (no service).
- `report-issue`: a lone option such as `--list` prints the usage instead of being filed as a problem.
- `attention`: only the latest QA verdict on the PR's current commit wakes a card, and a card that waits just for the merge sleeps through QA rounds.
- `kanban-doctor`: a product name in a quoted PR title is no longer read as a wait on the profile of the same name.
- Self-check: one program crashing is no longer reported as a kernel fault, and `kit-drift-ok` accepts `<path> <sha256>` for a local fix that is queued for the kit.
- `overlay.yaml` names the `timezone` setting: without it some plugins date things in UTC.

## 2.4.0 — 2026-12-23

- Hermes v1.0.8. `smart-unattended` is ported to the new script gate (it also covers `browser_exec`) and gained `--check`, so `update-hermes.sh` no longer restarts without it. `kanban-approval-wait` lost its worker part, which v1.0.8 does itself.
- `update-hermes.sh`: a restart scheduled for later (a timer) no longer counts as busy.
- `kanban-github`: a finished card that only names an open issue no longer closes it or marks it Done; the issue goes back to Backlog once.
- `android-emulator`: Vulkan off, 3 GB and 4 cores, and waits for first-boot work; Flutter apps crashed the emulator before.
- `heavy-slot --fresh` tests the commit that was checked out when the run was queued, in a clean copy that is removed afterwards. Checks that refuse a used checkout failed only after hours in the queue. The `--` before the command may be left out.
- `attention`: a card waiting for a named person's yes on a PR no longer wakes on the `qa-passed` label alone. A card waiting for QA on a PR now wakes on QA's changes even when it never linked that PR. `quota-status`: instruction-file requests and Hermes's own Claude transport don't count as coding runs.
- `private-docs-sync`: `--help` and unknown arguments print the usage instead of starting a sync; public SSH key fingerprints no longer hold a file back.
- `team-notification-here.patch`: a leading `@nohere` or `@silent` still works when Hermes puts its "Provider fallback" line above the reply (the word showed up in the message, and the team setting added an `@here`).
- `quota_lib`: a scheduled job's "quota exhausted (429)" line counts as a used-up limit. `kanban-github`: "after / blocked by / depends on / waiting for #N" in a card title no longer links the card to issue N.
- Review of the last week's changes. `coding-run stop` and a stopped `heavy-slot` now end everything the run started (a heavy build could outlive its stop and share the slot with the next one); `reap` leaves instruction-file requests alone and closes runs whose launcher died.
- `instruction-edit show` prints the full difference from the default branch, which is what `apply` approves; symlinked instruction files are refused.
- `hermes-backup.sh`: a missing extras database or a failed archive is reported instead of saved as an empty copy; the self-check warns when the backup drive is configured but not mounted. `workspace-clean` keeps fresh backups of old files (`cp -p`).
- `quota_lib`: a new short cooldown counts even after an older, longer one was cleared. `github-activity`: one repo's failure no longer makes the others post twice.
- `inbox`: `show` always lists everything; new questions the short digest leaves out still get their own note.
- `hermes-restart-idle` and `update-hermes.sh` count long-queued runs and ignore pending instruction-file requests. `model-follow` also updates spelled-out model names ("Opus 5.5") in SOULs and rules. `install.sh` links `coding-run`, `heavy-slot`, `instruction-edit` and `ghx`.
- Rules: don't park a draft PR on CI; leave messages meant for someone else; cross-reviews run through `coding-run exec`; clearer wording for high-risk merges, `@here`, releases and separate QA cards.
- `issue-digest`: marking a cron self-check "transient" keeps it open until a clean check or a new failed run, instead of reopening the same old failure again and again.
- `attention`: marking a draft PR ready no longer counts its old skipped GitHub Actions jobs as finished CI; a run counts only when GitHub shows it really ran on the current head, and a cancelled run is reported as failed.
- `interactive-visuals` 1.3.0: `templates/blocks.html` with ready-made number tiles, comparison table, labelled bars, flow and timeline; repeat reports reuse the last page and change only the data.
- `publish-artifact`: every published page gets a network block (Content Security Policy). Page code can't fetch, post or load images from the internet; scripts and styles load only from the chart library sites. The self-test checks it.
- `inbox`: on mornings other than Monday, the post shows only current-focus questions in full and collapses older ones into one line; Monday keeps the full list.
- `inbox`: escalated issues go to the person the assistant's note names, with that note as the ask (not "see the issues list" in the owner's brief); a "no new ask" note drops the item; post-launch waits sink to the bottom; asks whose date has passed are marked.
- Self-check: profiles sharing MCP sign-ins (`~/.hermes/shared-mcp-tokens`) must use one URL per OAuth server; Hermes v1.0.7 binds stored tokens to the exact URL, so a profile with a different URL silently loses its tools.
- Rule 79: every `kanban_*` call passes `task_id`, also on your own card in a card run (Hermes has no fallback to the current card).

## 2.3.0 — 2026-12-18

- README: Hermes v1.0.7 badge and tested-on line (all local patches applied unchanged; rehearsal 26/26 and 27/27).
- Rule 55: with auto mode ON, agents merge PRs themselves without a human PR approval (QA on the final head, threads resolved, checks green and required security sign-offs still apply; production deploys, releases and spending keep their human approvals).
- `hermes-restart-idle --poweroff`: the `--reboot` drain, then power the VM off so the host can apply cold-start changes (VM RAM) and start it again.
- `independent-review` skill: lens tasks set `option: review` when a `review` delegation route exists, so reviewers use that route (and its fallback) instead of inheriting the parent's model; synced the "save raw output first" step from the VMs.
- Rule 28: ordinary chat replies stay under about 150 words (longer goes in the issue/PR/doc with a short summary and link); no card ids, paths or command names in replies unless asked.
- Rule 15: unattended read-only lookups use `terminal`, not `execute_code`.
- `report-issue` also reads the problem text from stdin.
- `soul-learn` drops a date the lesson brings itself (it adds its own), so entries no longer start with a doubled date.
- A VM-local self-check scans the team account's recent GitHub comments for machine names, IP addresses and decisions credited to a person (VM-local).
- Rule 15: check a background process with `process_manage action=wait` (returns on exit), never a `poll` loop.
- Rule 71: no unchanged retries of a failing call; one browser call per form step, not per keypress or sleep.
- `update-hermes.sh` engages Hermes's own pause (ESTOP) while the tree is swapped and releases it after the patch checks or on any exit, so cron and card workers can't start on mixed old and new code.
- No personal names in code: attention's default owner-gate label is `needs-owner-review`, discord-send reads the owner's name from `HERMES_OWNER_NAME` ("From the owner" always works), and the team-notification patch strips a leading `@Owner`.
- `hermes-backup.sh`: optional `~/agents/backup-extras.txt` (one path per line) backs up databases and files outside Hermes (online SQLite `.backup`) into a private `extras-<date>.tar.gz` with the same retention and backup-drive copy.
- Self-check: private folders (backups, gcloud logs, archive) and Hermes `.db`/`.env` files must not be group/world-readable.
- Quota: a successful model call clears an earlier rate-limit cooldown mark for that provider.
- Rule 15: the first point no longer says to end the turn in a card run.
- Self-check: a scheduled script passes only when it equals its source or is exactly the wrapper install.sh writes (a file merely mentioning the source path no longer passes).

## 2.2.0 — 2026-12-17

- `setup/install.sh` leaves a plugin copy alone when its folder has a `LOCAL-EDITS` note (a deliberate local change to merge by hand).
- Self-check: kit plugins enabled in the default profile but missing from another profile (skips in `~/agents/plugin-profile-skips`).
- Rule 15: in a card run, `background=true` dies with the worker after the turn; longer commands run as `systemd-run --user --collect` jobs with a log and an exit file, and the card is parked until they finish.
- Rule 79: outside a card run, `kanban_*` calls need an explicit `task_id`.
- `setup/install.sh` writes scheduled scripts in `~/.hermes/scripts` as wrappers that run `~/agents/src` in place, not copies, so they can't drift; the self-check's fix text now says wrap or link, never re-copy.
- `outbound-guard`: machine-local public-ID URL patterns (`~/agents/outbound-guard-public-ids.txt`, one regex per line with named groups) skip public posting IDs inside those URLs only.
- `feeds list` hides `token=` values in feed URLs.
- `owner-controls`: `quota`, `pause` and `resume` now work for every person the gateway lets in, not only the owner (bots and other agents still can't trigger them); `~/agents/owner-ids` is no longer used.
- Self-check: warns when the Google Cloud CLI writes file logs (`core/disable_file_logging`), which can capture newly created keys.
- Rule 06: admins repair index-only SQLite integrity errors online (backup, REINDEX, integrity_check).
- Rule 18: what an owner pause means for agents (finish the step, hand off, don't work around it; chats continue).
- New plugin `owner-controls`: owner-only keywords answered without a model call. `quota` shows account usage; `pause` / `resume` gracefully stop and restart a team's background work (scheduled jobs, new Kanban cards, new background coding runs; running work finishes its step) while chats keep working. The quota guard and `quota-status --gate` enforce the pause (`~/.hermes/owner-pause.json`).
- README: Hermes v1.0.6 badge and tested-on line.
- Rule 15: one-off `systemd-run` jobs use `--collect` so finished or failed jobs don't linger as failed units.
- Hermes v1.0.5: every local patch applies unchanged (rehearsed on every machine). gateway-external-supervisor-test's
  stand-ins accept extra keyword arguments (v1.0.5 passes `repair=` to several gateway_runtime helpers).
- Docling Serve as a local service (agent-worker@docling, loopback :5001, CPU PyTorch, models preloaded, 4G cap):
  `install-devtools.sh docling`, then `install-services.sh <user> docling`. Tool `docling-convert` (file or URL ->
  Markdown file plus a one-line summary) and the `documents` skill.
- Rule 71: its own line forbids re-loading a skill already loaded in the session (118 of 121 repeat loads on one
  devops profile in a day had no compression in between).
- Rule 59: engineering the agents can do goes to the owning agent role even when a person is named as owner; ask a
  person only for what no agent can do (a workflow-file push, a sign-in, a secret or account, a payment, a decision).
- Self-check: patch checks now find `--check` in either quote style (four patches were skipped); warns when a profile's
  subagent tiers have no fallback while its model chain has one; warns when a newer kernel is installed than the one
  GRUB is pinned to.
- cli-update: also updates gh through the checksum-verified devtools step when a newer release exists.
- venv-extras-restore.sh is now in the kit (tools/maintenance), linked where update-hermes.sh and restart-idle call it,
  and exits quietly without a baseline.
- bin/hermes-sealed-env always prints one line (Hermes warned on every run otherwise); bin/gh drops `--comments` when
  `--json` is given.
- Rule 81: GitHub closing words (close/fix/resolve and their forms, with or without a colon) before #N close other
  PRs too; mention them as "see #N", and check `closingIssuesReferences` before merging.
- Rule 88 (dev and devops roles): check the failure paths QA round 1 keeps finding (timeouts, partial or lost
  responses, retries without duplicate side effects, main moving mid-run, reruns) before handing a PR to QA.
- hermes-restart-idle --reboot: stops the gateway before writing the dispatch list back, so the dispatcher cannot
  claim cards seconds before the reboot kills them.
- workspace-clean: removes anonymous Docker volumes no container uses after 2 days (`WORKSPACE_DOCKER_DAYS`).
- Self-check: reports approved, mergeable PRs idle for 12 h with no open card naming them (orphaned after the
  author and QA cards finished). `~/agents/pr-owners` lists the GitHub owners to watch.
- Self-check: reports kit tools edited on the machine after the kit's last change to them (an in-place fix that never
  reached the kit), using a kit clone at ~/hermes-hive-ops; `~/agents/kit-drift-ok` lists files that are local on purpose.
- board-sync: clearer messages for a missing or changing totalCount. local-supabase: `--cli-version` and a
  caller-selected Supabase CLI (the first `supabase` on PATH), so a pinned CLI version can run the stack.
- Rule 25 (all profiles): find out a fact yourself with your own access (machine, repo, consoles you are signed in to,
  public docs, earlier messages and their files) before asking anyone; ask only for the missing part.
- New `tools/discord-fetch`: download a Discord message's attachments by its link with fresh links (saved links
  expire after about a day). Rule 79: save files people share as input under the project's docs folder the same turn;
  an expired link means re-fetching, never asking the person again.
- attention: a parked card that names a Hermes background process (`proc_…`) is woken once when that process has an
  exit file, instead of waiting for its timer.
- inbox: three or more items with the same ask and the same people render as one grouped block listing their titles.
- attention: a parked card whose wait names other Kanban cards (`t_…`) is woken once when every one of them is done or
  archived, unless it waits on a person; a card that parked just after the card it waited for had closed stayed
  asleep for days.
- hermes-restart-idle: the short wait after a Kanban drain counts from when tasks and coding runs last cleared (it
  gave up at once on a passing cron run); Hermes's own Claude-subscription model transport no longer counts as a
  detached coding run. `test_max_wait.py`.
- attention: a quota-parked card wakes only below the wrap-up line (cap minus wrap margin), where the gate says ok,
  instead of waking at the cap and re-parking.
- Self-check: reports an empty `kanban/boards/<slug>/kanban.db` (Hermes reads it as a board, so finished cards'
  workspace cleanup fails).
- Self-check: warns when a SOUL is within 5% of `context_file_max_chars`, before Hermes starts dropping the middle of
  its rules.
## 2.1.0 — 2026-12-15

- Quota: a model-specific limit (e.g. Fable/Mythos weekly) no longer triggers caps, wrap-up warnings or the
  near-limit Claude Code check; it counts only once used up.
- Quota: `track` in quota-caps.json limits usage handling to the listed providers (others run until they refuse);
  quota-switch `demote` mode moves one subscription (e.g. Claude) behind the next provider while it is at or over a
  threshold, wherever it sits in the chain, and back once it is under; YAML lists at column 0 are read correctly.
- Issue handler job: don't attempt instruction-file edits in a scheduled run (the write guard needs a person; a blocked
  try only adds a "File-mutation verifier" warning); verify the text, prepare the branch, ask once.
- Rule 79: a card must stand alone (a worker cannot read Discord history or attachments; save the text or file and
  give the path).
- Rule 29: the how-to-reply line on Discord says to start a reply with words, not a tag (a tag-first message
  does not start the agent, so answers went unread).
- Issue handler job: run specific checks, not whole wrapper scripts, inside the cron run (lifecycle guard scan budget).
- Rule 29 (all profiles): layout for questions and pending items at any length (a **Do first** group, one block per
  question as `### Q<n> · <question>` with **Recommended:** and **Why:**, the same Q numbers on a re-list, duplicates
  asked once, a closing how-to-reply line).
- hermes-update-notice: one short readable message (headline, a bullet changelog for each stable release newer than the
  installed one, the release link, one small line with the local-patch risk); the raw GitHub notes are no longer pasted;
  opens with `@nohere`; `--preview` prints the message even when already announced.
- attention: 24-hour person-wait and CI-failure alerts read at a glance (bold headline, the ask quoted, card and
  details in small text, masked links, no shell command or double full stop); its post opens with `@nohere` so a
  team-notification setting adds no `@here`. kanban-doctor job template: message format (bold outcome, up to four short
  bullets, no ids or commands, `@nohere`).
- patches/yolo-shared-apply.py: with `HERMES_YOLO_ALLOW_SHARED=1` in `~/.hermes/.env`, `/yolo` may be switched on in
  shared chats (threads) too; everyone in that chat inherits the bypass, and the admin check still decides who may
  switch it on. Without the variable nothing changes.
- attention: a QA card waiting for checks wakes on green results even when its park reason mentions a human approval
  (QA never waits for one; a QA park slept 4 h past green checks).
- inbox: admin requests show as plain text (no issue id, reporter prefix or planning code) and long titles are cut at a
  word boundary.
- usage-report: shows only the limit windows a provider reports (a plan without a 5-hour window shows just
  its weekly line, no "not reported by provider").
- usage-report: a DeepSeek line (prepaid balance, spent today, since the last report, top-ups, a low-balance
  warning) where a `deepseek_api_key` is sealed; no model is used.
- discord-send: no automatic `@here` (each delivery opens with Hermes's `@nohere` unless the message starts with
  `@here` or `@silent`; the gateway's team-notification setting had put `@here` on every part of a long review), and
  several `--message` parts in one call are delivered strictly in order, each after the previous one is confirmed.
  Rule 28: long reviews use one call with one `--message` per part, questions packed several per part, tags only in
  the first part, the PDF via `--file` on the same call.
- Rule 28: long replies and reviews go out in parts with `discord-send` (short summary with real tags, one message per
  section, numbered questions with recommended answers) plus one PDF; no `.md` attachments, no tags inside files
  (Hermes files any reply over 8 Discord messages, where tags notify nobody). Rule 15: `execute_code` scripts state
  their purpose in a first-line comment. Overlay smart_policy: read-only `execute_code` scripts are routine.
- inbox: readable layout. Greeting with counts; "Do first" (up to 4: bold plain topic, issue link, age, quoted Ask/Why);
  "Quick decisions" bullets with the reason in small text; review asks in a compact grid; one entry per GitHub issue;
  no card ids, planning codes or usernames (`display` names in the config); link previews off; messages split between
  items. Rule 59: park reasons on people carry `Ask:` / `Why:` / `See #<issue>`, which the inbox shows as written.
- Self-check reports failed systemd units (user and system); expected ones go in `~/agents/failed-ok.txt`.
- quota: a worker stopped by a usage limit (RateLimitError + "cooldown N s (... provider reset)") marks that provider used
  up in the profile until the provider's reset, so the dispatcher stops restarting it every few minutes; a paid
  fallback whose key isn't sealed yet is shown as such and never counts as the answering provider.
- hermes-restart-idle: waits up to 30 min for live Hermes background processes (processes.json) before a restart
  (a restart killed background prechecks); a reboot also waits for claimed script-only cron runs.
- agent-worker unit template: SuccessExitStatus=75, so graceful restarts stop showing as unit failures.
- Rules review: rule 60 caps PR fix rounds at 5, then the owning person decides, with an analysis of the back-and-forth;
  PRs stay drafts until QA passes them and QA marks them ready (rule 87: workflows skip heavy jobs on drafts);
  a failed verdict on a separate QA card completes it and dev opens the next one. Waits on people park instead of block
  (rule 55, sections). New `@coding` group (role globs plus `<local rules>/coding-profiles`) gives solo coding agents
  the coding rules. Every rendered rule carries a `<!-- rule NN -->` marker. Generic rules (08, 10, 20, 30, 71, 77)
  now reach every profile; 74 excludes random; 86 is scoped to design/build roles. Sections: no reassign, no
  duplicate skill/conversation-size bullets, memory vs fact_store routing, one first-line shape.
- Rule 29 (all profiles): format for scanning (lists for two or more items, numbered steps, tables for items that share fields;
  Hermes renders tables on Discord as bold-label bullet groups).
- `kanban-stats` and rule 61: estimates use agent time (first pick-up to done, minus parks that wait on a person or
  on model quota) plus a 20% buffer; human approvals and decisions are listed as steps, not added as hours.
  Created-to-done made agents quote roughly twice the real work time.
- Quota: `deepseek` counts as a pay-per-use provider for `paid_api_fallback`, but only once its sealed key exists
  (`deepseek_api_key` or `DEEPSEEK_API_KEY`), so enabling paid fallback early doesn't resume work into credential failures.
- Self-check: flags a sealed credential that a systemd unit loads (`LoadCredentialEncrypted=`) but that is
  missing from `/etc/credstore.encrypted/`; the unit would fail at its next start (a deleted key took a gateway down).
- `tools/langfuse-digest`: weekly summary of what the official `langfuse` plugin traced (no model call), including
  tools a profile used for the first time, as an early prompt-injection signal. Hermes's default capture mode stores
  prompt and reply text; set `HERMES_LANGFUSE_CAPTURE=metadata` to keep only sizes, models, tokens, cost and tool names.
- Admin rule 05: the admin assistant updates official catalog plugins that the self-check reports behind the pin
  (no local edits, not in `~/agents/plugin-holds`), then runs the self-check and an idle restart. Hermes's own plugin
  auto-update stays off.
- Retired two local patches: `kanban-model-cap` (no card pins a scarce model any more; drop
  `kanban.max_in_progress_per_model`) and `failed-turn-reaction` (cosmetic; its anchor is gone in Hermes v1.0.3, so failed
  turns get Hermes's own reaction again after the next update).
- Config stays closer to Hermes's defaults: the overlay no longer sets `agent.max_turns` (Hermes default is unlimited),
  `agent.restart_drain_timeout`, `compression.protect_last_n`, `browser.inactivity_timeout`, the loop-guard thresholds or
  `prompt_caching.cache_ttl`. The overlay only merges, so on an existing install delete those keys yourself (and
  `max_concurrent_sessions: 0`, `compression.prepare_ahead`, `delegation.prefix_stagger_seconds` or
  `updates.pre_update_backup: false` if an older setup left them). Admin rule 05: set a key, patch or plugin only with a
  reason, and drop it when Hermes covers it.
- `kanban-github`: a bare `#N` after "Dependabot", "alert" or "advisory" in a card title no longer links an issue;
  optional `milestone_steps` (an explicit `Milestone step: NN` line in the card body picks an existing open
  milestone; never creates one), issue titles edited on GitHub are not overwritten, and an "Evidence-only wait"
  park is not woken by GitHub events. `tools/attention/test_waiting_issues.py` covers `waiting_issue_repos`.
- `attention`: a card also carries a PR when its own run summaries link it, so a QA "changes requested" round
  wakes an implementer whose comments only said "PR #N" (it slept until its timer).
- `usage-report`: optional line for a personal account's GitHub Actions minutes (`github_billing_user`), read with that
  account's own sealed fine-grained token (Plan: read-only), left out when no token is sealed;
  `tools/quota/set-github-billing-token` seals it without echoing it.
- `install-devtools.sh`: Supabase CLI v3 releases list only the versioned tarball in `checksums.txt`; the install
  verifies that file (falling back to v2's `supabase_<v>_checksums.txt`).
- Rule 79: no parent links under umbrella or epic cards that stay open (the child never starts).
- Config overlay: chat-title generation falls back to Claude Haiku 5.5 when the main provider is out.
- `inbox`: reads every "waiting on <who>" in a card's reason (it stopped at the first, so a wait on a person after a
  wait on the assistant never reached their list) and shows each person the sentence that names them.
- Rule 28: tag a person with their Discord mention (`<@user id>`); a plain `@name` shows as text and notifies nobody.
- Config overlay: conversation compaction runs on `gpt-6.1-terra` at medium effort (half Sol's per-token price) with a
  Claude Sonnet 5.5 fallback for when the Codex quota is out, instead of the main model at low effort.
- `patches/rehearse.sh <tag>`: applies every local patch to a fresh clone of a Hermes tag (scratch HOME) and
  reports the patch-check count, before any real update. `patches/update-hermes.sh`: the update run (wait for idle,
  set patches aside, update, restore venv extras, re-apply, restart only at N/N). It retries an update that applied
  nothing (GitHub lookups can time out), and on failure restores the saved patch diff exactly, because the
  `--backup` patches can't be re-run bare.
- Rule 87 (ops-core, team, dev, qa, devops and architect profiles): CI minutes cost money. Run checks locally first, keep PRs
  draft until they pass, batch fix-up pushes, no blind re-runs, and cost-aware workflows: path filters, cancel
  superseded runs, timeouts, the smallest runner, no duplicate run on `main` for a tree the PR already passed.
- Self-check: reports a profile whose model chain has a fallback but whose approval checks don't
  (`auxiliary.approval.fallback_chain` empty), since its commands stall whenever the main provider is used up.
- Removed `tools/maintenance/hourly-provider-usage.py`: `tools/quota/usage-report` replaces it (same output; the
  GitHub org and Blacksmith repos come from `~/agents/usage-report.json` or the same env vars). Its leading `@silent`
  needs `patches/team-notification-here.patch` on the machine; without it Discord shows the word.
- private-docs-sync: commits someone else pushes to the mirror are overwritten at the next run and reported once,
  instead of breaking the sync.
- New `tools/private-docs-sync`: a no-model job mirrors the agents' working documents into a private GitHub repo
  (secret-scanned, scratch and clones skipped); `--link <path>` gives a document's GitHub link, and ops-core rule 84
  tells agents to include it when they share a document.
- New `tools/quota/usage-report` (from a VM): a no-model cron script posting Codex and Claude usage with reset times;
  optional GitHub Actions and Blacksmith minute lines come from `~/agents/usage-report.json`.
- New patch `kanban-notify-quota-hold-apply.py`: Kanban completion notices for a quota-paused profile wait until quota
  returns instead of waking a session that fails and posts "Your request was not processed" in chat.
- New patch `process-lost-notice-apply.py`: startup recovery tells the waiting session when a background process died
  while the gateway was down, instead of dropping it silently (a reboot had left a chat thread idle for 41 hours).
- hermes-restart-idle `--reboot` also waits for live `claude -p` / `codex exec` processes, not only runs with a
  RUNNING status file.
- searxng-tuned: a query with no results anywhere is logged at INFO (it was a warning, so narrow agent searches
  became issues); warnings stay for real errors and for most engines being down.
- Patch kanban-schedule-reason: the tool description now opens with the required reason, because a deferred tool
  shows agents only its first sentence; each edit checks its own text, so a file can take more than one edit.
- quota-status (from a VM): the coding-run gate counts live `claude -p` / `codex exec` processes and serves waiters
  first come, first served. attention (from a VM): an opt-in wake for one parked card when a named web-publish run
  reaches a terminal state.
- Token savings: new `tools/skill-split` (`skill-split`, `bullet-index`) moves a grown skill's case notes into
  `references/` files behind a one-line index; the self-check reports agent-maintained skills over 30k characters;
  ops-core rule 84 tells agents to add lessons as reference files instead of new SKILL.md sections.
- searxng-tuned: sends its engine list without `categories` (that made SearXNG run every general engine, so the
  excluded Bing kept leaking in); engines are now yahoo, duckduckgo, mojeek, mwmbl, wikipedia, github and
  stackoverflow (Google, Qwant and Startpage block self-hosted instances; Brave's parser in SearXNG 2026.12.6 returns
  host-less links); host-less result URLs are dropped. The sealed-env example maps `BRAVE_SEARCH_API_KEY`.
- feeds skill 0.2.0: the admin assistant owns the feed list (add, filter, recategorize, remove); other agents add and
  filter freely and ask before removing a feed they didn't add; categories group feeds by reader.
- New `tools/release-announce`: a no-model job that posts each new GitHub release (web deploy, APK) to a team
  channel with a short changelog from the release notes.
- New `tools/flutter-sdk`: `flutter`/`dart` wrappers that give each engineering profile its own writable SDK
  (`~/work/sdk/flutter-<profile>`), falling back to the shared one.
- Self-check: once the Google Cloud or Firebase CLI is signed in, a sign-in that stops working is reported.
- New patch `kanban-timed-park-apply.py` (from a VM): operator-only replacement of a card's calendar wake-up with an
  event wait, in one transaction.
- ops-core rule 15: never background inside a command (`&`, `nohup … &`, `setsid` in a foreground call); pass
  `background=true`. The terminal refused it 22 times in three days, each costing a re-send.
- attention: a card parked on a model quota that names both Claude and Codex wakes when either is back (the earlier
  reset), instead of waiting for both; unknown usage still never wakes a card.
- attention: "Waiting on a person" posts skip cards parked on a model quota or on a PR, checks or another agent's step;
  CI-failure posts cover only repos the account can push to (not SDK or upstream checkouts such as flutter/flutter).

## 2.0.0 — 2026-12-09

Requires Hermes Agent v1.0.0. Tested on v1.0.0 and Ubuntu 26.04.

### Breaking
- The patches target Hermes Agent v1.0.0; they no longer apply to v0.23.x. Update Hermes first, then run
  `setup/install.sh --steps patches`.
- The old dashboard service (:9119) is gone: `setup/services/run/dashboard.run`, `ui-password dashboard` and the
  dashboard restart in `hermes-restart-idle`. Use the Webapp (:9120); disable `agent-worker@dashboard` if it's
  still enabled.
- `holographic-split-keywords` and `directsdk-lenient-tool-json` are removed: update those plugins with
  `hermes plugins update <name>` in every profile instead.

### Changes
- attention: `waiting-on-me` also lists open GitHub issues assigned to `github_owner` in the configured
  `waiting_issue_repos` (gate labels first); a `*-dev`/`*-devops` card parked only for a coding-CLI quota reset with a
  timer is no longer woken early by PR approvals or checks. Both came from edits made on the VMs.
- local-supabase: storage-api and imgproxy are trimmed only when the repo's `[storage]` settings don't use them.
- Self-check: reports catalog plugins behind the catalog's pin, per profile, with the update command; names in
  `~/agents/plugin-holds` are held back on purpose and skipped.
- Removed `holographic-split-keywords` and `directsdk-lenient-tool-json`: the catalog's Holographic 0.41.0 and
  claude-subscription-directsdk 0.5.2 carry both fixes upstream.
- Self-check: every `config.yaml` must load the way Hermes reads it (duplicate keys refused); a profile whose config
  doesn't load runs on Hermes's defaults.
- Retired the old dashboard service (:9119): Hermes 1.0 runs dashboard chats in the gateway and deprecates
  `hermes dashboard`; the Webapp (:9120) is the web UI. `ui-password dashboard` and the dashboard restart in
  `hermes-restart-idle` are gone; `setup/services/run/dashboard.run` is removed.
- Overlay: `prompt_caching.cache_ttl: auto` (Hermes 1.0 keeps a 1h cache for chats people type into, 5m for
  cards, cron and subagents), `delegation.auto_resume: true` and `delegation.max_iterations: 250` (1.0 removed the
  subagent step cap). Plugin manifests now declare the hooks and tools they register, so `hermes plugins validate`
  passes for approval-notify and quota-alert (vault-guard still notes its deliberate, fail-safe wrap of the vault
  revocation functions).
- Hermes Agent v1.0.0: `smart-unattended`, `kanban-reschedule` and `kanban-schedule-reason` ported (rehearsed on a
  v1.0.0 checkout before touching the VMs). With the port, unattended `execute_code` in a `smart` mode goes to the
  guardian again instead of being auto-approved.
- Agents answer from their own area (ops-core rule 31): their profile plus their project team, which share context.
  Subscriptions, quotas, logins and VM upkeep are the admin's, so agents no longer ask the owner to renew or reset
  anything. `waiting-on-me` shows only the caller's area (the admin or `--all` sees everything), and the quota
  footer on replies no longer suggests checking for a limit reset.
- Hermes Agent v0.23.6: `smart-unattended`, `guardian-filter-retry`, `kanban-approval-wait`, `kanban-pr-guard-author` and
  `delegation-fallback` ported to the new layout (`approval/`, `agent/subagents/routes.py`,
  `hermes_cli/kanban_db_respawn_guard.py`); `kanban-stale-auth` dropped (fixed upstream by #161725).
  `setup/install.sh --steps patches` now passes the exact `--backup` that `kanban-approval-wait` and
  `kanban-qa-handback` need, so they no longer fail silently after an update.
- `quota-status`: the Claude Code and Codex CLI gates also say paused while `max_coding_runs` detached runs
  (default 3, `~/agents/quota-caps.json`) are running, with a retry time 30 minutes out, so the coding cards parked
  on a quota reset start a few at a time instead of all at once.
- ops-core rule 60: a blocker verdict on a separate QA card goes on the PR as "QA round N — changes requested" (which
  wakes the implementer's card) and the QA card parks on the PR's checks; `kanban_request_changes` is only for cards
  that came through review. It was refused about 40 times a week, and the fallback block sent cards to triage.
- `claude-code-tickets` skill: send the detached `setsid` launch with `background=true`. Hermes refuses `setsid` in a
  foreground command, which cost a resend about 40 times a week.

## 1.0.0 — 2026-12-07

First tagged release, after five weeks of daily use on the machines (335 commits since 1 Nov 2026). Tested on Hermes Agent
v0.23.5 and Ubuntu 26.04.

### Included
- **Installer** (`setup/install.sh`): idempotent steps with backups, covering:
  - bin, tools, plugins and patches;
  - skills and third-party pieces;
  - config overlay, SOUL sections, health check, jobs and brain.
- **Supporting setup:** a systemd service template; `setup/test-vanilla.sh` for a throwaway-home install test.
- **`ops-core` plugin:** shared agent rules kept in one place and written into every SOUL, a guest guard, and the
  `hermes ops <tool>` commands.
- **About 30 patches to Hermes Agent:**
  - Kanban reliability (guardrail blocks, loop holds, reschedule, schedule reasons, model caps, stale auth);
  - Discord (leading mentions, clarify cards, quiet status lines, typing);
  - smart approvals for unattended runs;
  - backups and delegation fallbacks.
  - Each patch names its upstream issue or pull request.
- **Kanban tools:**
  - `kanban-doctor` repairs stuck cards;
  - `attention` resumes cards on PR approvals, merges, finished checks and finished coding runs;
  - `kanban-github` mirrors cards to GitHub Projects;
  - `heavy-slot` queues heavy test runs;
  - `kanban-stats`, `pending-human` and `inbox`.
- **Quota tools:** `quota-status` with gates for scheduled work, Claude Code and Codex CLI. The quota guard pauses and
  resumes jobs, `quota-switch` swaps a nearly used-up primary provider, and opt-in paid API fallbacks keep agents
  running.
- **Maintenance:**
  - the daily self-check (`agent-health.sh`) with private-terms scanning;
  - backup, update notice, `workspace-clean`, `model-follow` and `config-track`;
  - `hermes-restart-idle`, which restarts the gateway, or reboots the VM with `--reboot`, only when idle.
- **Skills:** `claude-code-tickets` and team skills adapted from `elephant-goldfish-model` and `mattpocock/skills`.
- **Devtools installer:** checksum-verified Claude Code, Codex CLI, gh, Flutter, Supabase CLI and Deno, plus extras.
- **Checks:** `setup/check.sh` and CI (syntax, shellcheck, standalone selftests).
