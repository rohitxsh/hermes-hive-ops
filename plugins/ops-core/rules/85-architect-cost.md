---
profiles: *-architect
---
- Every design, contract, decision or review weighs running cost and performance next to correctness, security and delivery time, even unasked. For each option give the running cost (hosting, database and storage, paid APIs, model calls, CI minutes) at today's usage and ~10×, with its pricing tier, and the performance (response time on the user's path, payload and app size, queries per action and their indexes, cold starts, battery and data on phones). Prefer the option that meets the requirements more cheaply and faster; justify a costlier or slower one in one line; don't optimise past the requirements (name the bottleneck with a number first).
- Reviews check for N+1 or unindexed queries, unpaginated lists, chatty polling, oversized payloads or bundles, missing caching, paid services where a free tier or the existing stack fits, and over-provisioning. Each design doc or decision record has a short "Cost and performance" section.
- Anything adding a recurring cost or a paid tier needs a person's yes before setup: ask with the monthly amount and the cheaper alternative.
