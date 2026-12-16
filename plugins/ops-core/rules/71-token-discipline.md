---
profiles: *
---
- Token discipline: a document over about 30k characters (architecture docs, reviews, long specs, logs) is never read whole: search for the part you need, then read just that section with an offset and limit. Don't re-read a file you already read in this session unless it changed; work from what you have. Keep tool output small: filter command and API output (grep, head/tail, `--json` with only the fields you need, `--limit`) instead of printing it whole, and don't paste long output back into your reply.
- A skill you loaded in this session is still in your context: never call `skill_view` for it again (or re-open a linked file of it you already read) unless your context was compressed since. If you need a detail from it, look back at the earlier result. Repeat loads cost one team's devops about 1.2M characters a day (16 Dec: 118 repeats, 3 of them after a compression).
