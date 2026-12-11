#!/bin/bash
# Rehearse this VM's local patches on a fresh clone of a Hermes tag: rehearse.sh <tag> [patch dir]
# Nothing outside $R is touched; the scripts resolve ~/.hermes/hermes-agent from HOME.
set -uo pipefail
TAG=$1; P=${2:-$HOME/agents/src/hermes-local-patches}; R=$HOME/rehearse-$TAG; A=$R/.hermes/hermes-agent
HPY=$(ls -d $HOME/.hermes/tools/python-*/bin/python3 | sort -V | tail -1)
URL=$(git -C $HOME/.hermes/hermes-agent remote get-url origin)
rm -rf $R; mkdir -p $R/.hermes
git clone -q --depth 1 --branch $TAG "$URL" $A 2>&1 | tail -1 || exit 1
cd $A
for f in $P/*.patch; do
  case $f in *smart-unattended-approvals.patch) continue;; esac
  git apply --check $f 2>/dev/null && { git apply $f; echo "  $(basename $f): applies"; } || echo "  $(basename $f): FAILS"
done
BK=$R/targets; mkdir -p $BK
withbak() { local s=$1 t=$2; shift 2; [ -f "$A/$t" ] || { echo "  $s $*: TARGET MISSING $t"; return; }
  cp -p "$A/$t" "$BK/$(echo $t | tr / _)"; echo "  $s $*: $(HOME=$R $HPY $P/$s --backup "$BK/$(echo $t | tr / _)" "$@" 2>&1 | tail -1 | cut -c1-150)"; }
[ -f $P/kanban-approval-wait-apply.py ] && { withbak kanban-approval-wait-apply.py approval/gateway_wait.py --part wait; withbak kanban-approval-wait-apply.py agent/managed_worker.py --part worker; }
[ -f $P/kanban-qa-handback-apply.py ] && withbak kanban-qa-handback-apply.py hermes_cli/kanban_db.py
for f in $P/*-apply.py; do
  case $(basename $f) in kanban-approval-wait-apply.py|kanban-qa-handback-apply.py) continue;; esac
  echo "  $(basename $f): $(HOME=$R $HPY $f 2>&1 | tail -1 | cut -c1-150)"
done
ok=0; n=0; bad=""
for f in $P/*-apply.py; do grep -q -e "--check" $f || continue; n=$((n+1))
  if HOME=$R $HPY $f --check >/dev/null 2>&1; then ok=$((ok+1)); else bad="$bad $(basename $f)"; fi; done
echo "REHEARSAL $TAG: patch checks $ok/$n${bad:+ failing:$bad}"
echo "  compile: $(HOME=$R $HPY -m compileall -q $(git -C $A diff --name-only | sed "s|^|$A/|") >/dev/null 2>&1 && echo ok || echo ERRORS)"
