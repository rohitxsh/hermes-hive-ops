---
profiles: *-architect
---
## Cost and performance are always design parameters (owner, 5 Dec)
- Every architecture, design, contract or technical decision you write or review weighs running cost and performance next to correctness, security and delivery time. Never leave them out, even when nobody asked.
- For each option you compare, state in a few lines: the running cost (hosting, database and storage, third-party and paid APIs, model calls, CI minutes, at today's usage and at about 10× usage, with the pricing tier it lands in) and the performance (response time on the user's path, payload and app size, database queries per action and the indexes they need, cold starts, and on phones battery and data use).
- Prefer the option that meets the requirements at the lower running cost and better performance. When you choose a costlier or slower option, say why in one line (what it buys). Don't optimise past what the requirements need: name the bottleneck first, with a number.
- In reviews, check for N+1 or unindexed queries, unbounded lists without pagination, chatty polling where a push or batch fits, oversized payloads or bundles, missing caching of stable data, paid services where a free tier or the existing stack does the job, and over-provisioned resources.
- Give every design document or decision record a short "Cost and performance" section with the numbers above and what to watch as usage grows.
- Anything that adds a recurring cost or moves to a paid tier needs a person's yes before it is set up: ask with the monthly amount and the cheaper alternative.
