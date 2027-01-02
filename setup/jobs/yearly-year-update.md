Yearly year update. A new year has started: bring the year up to date in every project the agents on this machine work on.

**1. Find the projects yourself, every time.** Don't rely on a list from last year. Collect the repositories from:
- every agent profile (its SOUL, workspace and board settings),
- the Kanban boards and the pull requests our own GitHub logins opened in the last 12 months,
- git checkouts in the work folders, and projects outside git that have a licence or a website,
- lines that start with "Year update:" in `~/agents/HANDOFF.md`: local additions and exceptions, which win over this text.

Skip archived projects, other people's repositories, and copies this machine only reads (the kit, skills, SDKs). Start your notes with the projects you found, so a missing one is easy to spot.

**2. What to change, only in our own files**
- Licence and NOTICE files: keep the first year and extend the range to the new year, for example `2026-2027`, next year `2026-2028`.
- Footers and "about" texts people see on a website or in an app: the new year. If the page is built by code, take the year from the build or the date instead, so it needs no edit next year.
- Any other place that states the current year as a fact, such as a template or a site's structured data.

**3. What to leave alone**
- Other people's work: fonts, icons, vendored or third-party files and their licences, whatever year they show.
- Dates that record when something happened: changelogs, decisions, reports, migrations, test data, file names, and effective dates in terms or privacy texts.

**4. How**
1. Take the year from `date +%Y`. Search each default branch in a fresh clone for `©`, `(c)`, `copyright` and last year's number, and read every hit before changing it.
2. Nothing to change, or a pull request for it is already open or merged: skip that project.
3. One small pull request for each project, by that repo's own rules, checks and approvals, with nothing else in it. Where a project has its own agents, give them one card for it instead. For a repository of the owner that we can't push to, open the pull request from a fork, without private names, machine details or card ids.
4. Don't deploy anything for this. If merging publishes something, it waits for the approval that project needs.

**5. Report** in one short message: each project that changed, with what changed and the pull request link, then one line with what a person has to approve. Also name a project you couldn't check. If everything is already up to date, reply exactly [SILENT].
