#!/bin/bash
# Repository checks, run locally or in CI (.github/workflows/checks.yml):
#   setup/check.sh            syntax of every shell and Python file, shellcheck errors, standalone selftests,
#                             regression tests (tools/*/test_*.py)
# Selftests run with an empty HOME, so nothing on this machine is read or changed. Ones that need a live Hermes
# install (a hermes-agent checkout, its runtime packages, Chromium, installed copies) are skipped by name below.
set -uo pipefail
cd "$(dirname "$0")/.."
fail=0
note() { printf '%s\n' "$*"; }

files=$(git ls-files)
sh_files=(); py_files=()
for f in $files; do
  [ -f "$f" ] || continue
  case "$f" in
    *.sh) sh_files+=("$f") ;;
    *.py) py_files+=("$f") ;;
    *) first=$(head -n 1 "$f" 2>/dev/null)
       case "$first" in
         '#!'*python*) py_files+=("$f") ;;
         '#!'*bash*|'#!'*/sh) sh_files+=("$f") ;;
       esac ;;
  esac
done

note "== syntax: ${#sh_files[@]} shell, ${#py_files[@]} Python files"
for f in "${sh_files[@]}"; do bash -n "$f" || { note "FAIL bash -n $f"; fail=1; }; done
for f in "${py_files[@]}"; do
  python3 -c 'import ast, sys; ast.parse(open(sys.argv[1], encoding="utf-8").read(), sys.argv[1])' "$f" \
    || { note "FAIL python syntax $f"; fail=1; }
done

note "== scripts are executable (an install copies the mode, and a command without it stops working)"
while read -r mode _ _ f; do
  [ "$mode" = 100644 ] && [ -f "$f" ] || continue
  h=""; IFS= read -r -n 2 h < "$f" 2>/dev/null
  [ "$h" = '#!' ] && { note "FAIL $f starts with #! but is not executable: git update-index --chmod=+x $f"; fail=1; }
done < <(git ls-files -s 2>/dev/null)

if command -v shellcheck >/dev/null; then
  note "== shellcheck (errors only)"
  shellcheck -S error "${sh_files[@]}" || fail=1
else
  note "== shellcheck not installed: skipped"
fi

note "== changelog: @words are written as code (release notes come from it, and GitHub tags the account with that name)"
python3 - <<'PY' || fail=1
import re, sys
text = re.sub(r"```.*?```|`[^`\n]*`", "", open("CHANGELOG.md", encoding="utf-8").read(), flags=re.S)
bare = re.findall(r"(?<![\w/@.])@[A-Za-z][\w-]*", text)
sys.exit(f"FAIL CHANGELOG.md: put backticks around {', '.join(sorted(set(bare)))}" if bare else 0)
PY

note "== documents: relative links resolve, and commands that rules, jobs and skills name are linked by install.sh"
python3 - <<'PY' || fail=1
import glob, os, re, subprocess, sys
files = subprocess.run(["git", "ls-files"], capture_output=True, text=True).stdout.split("\n")
bad = []
for f in (f for f in files if f.endswith(".md") and os.path.exists(f)):
    if f.startswith(("skills", "plugins", "tools")): continue   # third-party texts link inside their own trees
    text = re.sub(r"```.*?```", "", open(f, encoding="utf-8").read(), flags=re.S)
    for link in re.findall(r"\]\((?!https?:|mailto:|#)([^)#\s]+)", text):
        if not os.path.exists(os.path.join(os.path.dirname(f), link)): bad.append(f"{f}: link to {link}")
install = open("setup/install.sh", encoding="utf-8").read()
optional = {"inbox", "private-docs-sync", "studioctl", "flutter"}   # need their own setup, described where they are named
said = "\n".join(open(p, encoding="utf-8").read() for g in ("plugins/ops-core/rules/*.md", "setup/jobs/*.md", "setup/soul/sections/*.md",
                 "setup/examples/**/*.md", "skills/*/SKILL.md") for p in glob.glob(g, recursive=True))
for f in files:
    m = re.fullmatch(r"tools/([\w-]+)/([\w-]+)", f)
    if m and m[2] not in optional and re.search(rf"`{re.escape(m[2])}[ `]", said) and f" {m[1]}/{m[2]} " not in install:
        bad.append(f"{f}: named in a rule, job, skill or template but not linked by setup/install.sh")
for b in bad: print("FAIL", b)
sys.exit(bool(bad))
PY

# needs a hermes-agent checkout, Hermes's runtime packages, Chromium or an installed copy
skip_re='^patches/(kanban-notify-quota-hold|process-lost-notice|backup-vanished|clarify-card-retire|delegation-fallback|kanban-guardrail-block|kanban-reschedule|leading-mention|loop-hold|md-as-pdf|pr-rules-plan|quiet-plugin-loggers|quiet-recall-status)-apply\.py$|^plugins/(local-extract/extractor|searxng-tuned/provider)\.py$|^tools/(artifacts/publish-artifact|md-pdf/md-pdf)$'
# Each test gets its own empty HOME, so four run at once; a failed one prints its last lines in one piece.
results=$(mktemp -d); export results
run_test() {   # run_test selftest|test FILE
  local f=$2 run=python3 home out rc
  case "$(head -n 1 "$f")" in *bash*|*/sh) run=bash ;; esac
  home=$(mktemp -d); out=$(mktemp)
  if [ "$1" = selftest ]; then (cd "$home" && HOME="$home" PYTHONPATH="$root/tools/quota" timeout 300 "$run" "$root/$f" --selftest) >"$out" 2>&1 </dev/null
  else HOME="$home" timeout 300 python3 "$f" >"$out" 2>&1 </dev/null; fi
  rc=$?
  if [ "$rc" = 0 ]; then echo "$f" >>"$results/ok"; else { echo "FAIL $1 $f (exit $rc)"; tail -n 15 "$out"; } >"$results/fail.$$"; fi
  rm -rf "$home" "$out"
}
export -f run_test; root=$PWD; export root
note "== selftests and regression tests"
todo=()
for f in $files; do
  [ -f "$f" ] || continue
  case "$f" in
    *.md|setup/check.sh) continue ;;
    tools/*/test_*.py) todo+=(test "$f"); continue ;;
  esac
  grep -qE '"--selftest"|--selftest\)|selftest\(\)' "$f" 2>/dev/null || continue
  if [[ "$f" =~ $skip_re ]]; then note "skip $f (needs a Hermes install)"; continue; fi
  todo+=(selftest "$f")
done
printf '%s\0' "${todo[@]}" | xargs -0 -n 2 -P 4 bash -c 'run_test "$1" "$2"' _
for r in "$results"/fail.*; do [ -f "$r" ] && { cat "$r"; fail=1; }; done
passed=$(cat "$results/ok" 2>/dev/null | wc -l)
note "== $passed of $(( ${#todo[@]} / 2 )) tests passed"
[ "$passed" = $(( ${#todo[@]} / 2 )) ] || fail=1
rm -rf "$results"
[ "$fail" = 0 ] && note "all checks passed" || note "checks failed"
exit "$fail"
