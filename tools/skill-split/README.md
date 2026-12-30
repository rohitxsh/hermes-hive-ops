# skill-split

Agents append lessons to the skills they use, and a skill is re-read in full on every load and carried through the
rest of that run. Grown skills (60-100k characters) become a large, repeated token cost. These two tools shrink a
skill without dropping anything:

- `skill-split SKILL.md --keep "Heading" ... [--keep-from ORIGINAL.md] [--apply]` moves every section that isn't kept
  (by default: not in the original or kit version of the skill) verbatim into `references/<slug>.md`, and leaves a
  "Case notes" index with one line per moved section (heading + first sentence).
- `bullet-index SKILL.md "Section" K [--apply]` keeps the first K bullets of a long lesson list, moves the rest to
  `references/<section>.md` and lists their bold titles with a `grep` line, so an agent pulls only the matching entry.

Both print the before/after size without `--apply`, and write a `.bak-<date>-split` backup when applying. The
self-check reports agent-maintained skills over 30k characters (`~/agents/skill-size-holds` lists exceptions), and
ops-core rule 84 tells agents to file new lessons under `references/`.
