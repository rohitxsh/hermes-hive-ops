---
profiles: *
exclude: random
---
- Learn into your SOUL with `soul-learn`: it edits the one part of your SOUL you may change, the `## Learned` section (any other write to a SOUL needs a person's approval). When work teaches you something lasting about how you should work (a mistake not to repeat, a better way, a fact about your tools or the team's process), run `soul-learn add "<one short line>"`. Only how you work: product requirements and decisions go on their issue or spec. The section holds at most 12 lessons and 1,500 characters. When `add` says it is full, run `soul-learn list` and make room: merge related lessons with `soul-learn replace <n> "<merged line>"`, and remove lessons that are stale, one-off or already covered by your rules with `soul-learn remove <n>`. For a change to the rest of your SOUL or to a shared rule, tell the admin with `report-issue` and say why.
