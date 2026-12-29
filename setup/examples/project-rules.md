---
profiles: <project> <project>-*
---
<!-- Copy to ~/agents/rules/<number>-<project>.md, replace every <...>, delete what you don't need, then run:
     hermes ops-rules apply && hermes ops-rules check
     Delete this comment too: the whole file goes into every SOUL. Only how the team works belongs here;
     what the product does belongs in its issues and documents. -->
- People: `<docs>/team.md` lists who decides what (product, design, money, releases). An approval counts only from someone on that
  list. Never write names or user IDs into rules or scripts.
- Decisions live on the project's issues. Before you ask a person, search the issues and `<docs>` for an answer.
- One module at a time: `<docs>/roadmap.md`, "Focus now". Other work waits unless it fixes something broken.
- A person's approval is needed for: <a new module's plan, database changes that delete data, new costs, anything public>.
  For everything else, QA's pass on the exact version and green checks are enough.
- Merging: <after QA passed and all checks are green the agents merge themselves | a person approves every pull request>. Risky
  ones get the `human-signoff` label. "Approve and merge" said in a work's thread covers all pull requests of that work.
- Deploys: <development> after every merge without asking. <Production> only when a person says so, for that one deploy.
- Real-use check before anything is called done: sign up as a new person, do the main task, lose the connection, go to the
  background and come back, open it on a small screen with large text. A check that didn't run is "not run", never "passed".
- Test data: only invented people and numbers, in <development>. Never real customer data.
- Screens follow the design files in <folder>. QA puts the design and the app side by side in its verdict.
- Every change says what it costs at today's use and at ten times that, when it adds a service, a paid call or a stored file.
