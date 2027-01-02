---
name: drift-report
description: >-
  Compare a project's documents (architecture contracts, specs, READMEs, setup guides, runbooks) with the current code,
  correct outdated guides and report where contracts diverge: missing features, missing fields, hardcoded values where logic was designed, different patterns
  or libraries than proposed, and code no document covers. Use for the scheduled weekly drift check or when asked to
  "check drift" / "do the docs still match the code".
license: Apache-2.0
metadata:
  adapted_from: "google/elephant-goldfish-model egm-drift-report (Apache-2.0)"
---

# Drift report: documents vs code

1. **Inputs.** The repo and its documents: contracts (usually `docs/architecture/` and `docs/specs/`) and guides (every
   other `*.md`: READMEs, setup and run guides, runbooks, `AGENTS.md`). Never switch, edit, commit or push in the team's checkout: other agents work in it. Check the
   default branch in a temporary detached worktree and remove it afterwards:
   `git -C <repo> fetch -q origin && git -C <repo> worktree add --detach /tmp/drift-<repo> origin/main` …
   `git -C <repo> worktree remove --force /tmp/drift-<repo>`.
2. **Guides.** Take the commit of the last report. Check the guides that changed since then, or whose folder or named files
   did (`git log --name-only <commit>..origin/main`). In the month's first run, or without an earlier report, check all.
   For each: do the files, commands, flags, settings, versions, ports and links it names exist and mean what it says
   (read the code or run `--help`, nothing that changes state)? Is something called planned that is built, or the other
   way round? Does a feature list miss a feature people can use? Skip changelogs, decision records and dated reports:
   they describe their day.
3. **For each contract, one at a time** (so tool output stays small):
   - Read it. Note its intent and every concrete name it mentions: files, classes, functions, tables and fields,
     endpoints, config keys, libraries.
   - Find the matching code (paths in the doc, otherwise search for the names). If you had to search, note that the
     doc should link the file directly.
   - Read the current code, not your memory of it.
   - Report only differences:
     - **Missing feature:** described, not implemented.
     - **Incomplete model:** a class, table, struct or schema missing fields the doc specifies.
     - **Logic shortcut:** hardcoded values where dynamic logic was designed.
     - **Architectural divergence:** different pattern, library or flow than the doc proposes.
     - **Undocumented code:** significant logic no document or README covers.
   - Mark each 🔴 (behaviour or security differs from the contract), 🟡 (the doc is wrong or incomplete about real
     behaviour) or 🟢 (cosmetic, naming, links).
4. **Write** `<YYYY-MM-DD>_DRIFT_REPORT.md` in the project's private notes folder (for example
   `~/work/<project>/docs/drift/`), never in the repo or on GitHub:

   ```markdown
   # Drift report <date>: <repo> at <commit>
   ## <document name>
   - 🔴 <what differs> (doc: §/line; code: path:line)
   (or "No drift detected.")
   ```
5. **Act on it.** No drift: one line in your channel. Drift found: a short summary there, and:
   - outdated guides: correct them in one docs-only pull request from a branch of your temporary worktree, under the
     project's usual review and merge rules. Change only what is wrong, and delete stale text rather than add to it.
     Skip it while last week's is still open: add to that one. `AGENTS.md` and `CLAUDE.md` follow your rule on
     instruction files.
   - a contract that is out of date: a Kanban card for its owner (architect); code that misses a contract: a card for dev.
