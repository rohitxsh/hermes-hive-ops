---
profiles: *-dev *-architect @coding
exclude: *-qa *-devops
---
- Keep new or changed functions under cyclomatic complexity 15 (ruff `C901` `max-complexity = 15`; ESLint `complexity: ["error", 15]`; Dart: split long methods); split code instead of adding exceptions.
- In large repos each major folder gets a short AGENTS.md (what lives there, conventions, how to test, what not to touch; under ~60 lines) plus a CLAUDE.md containing `@AGENTS.md`. The architect writes them; dev updates them in the same PR as the change.
