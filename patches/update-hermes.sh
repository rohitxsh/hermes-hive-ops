#!/bin/bash
# Update Hermes on this VM: wait for idle, set the local patches aside, update, restore venv extras, re-apply the
# patches, and queue a graceful restart ONLY when every patch check passes.
# Rehearse first: `rehearse.sh <tag>` applies every patch to a fresh clone of the tag; port any failure before this.
# On a failed update the saved patch diff is restored exactly (the --backup patches can't be re-run bare).
set -uo pipefail
export PATH=$HOME/.local/bin:$PATH
H=$HOME; HH=$H/.hermes; A=$HH/hermes-agent; P=$H/agents/src/hermes-local-patches; D=${D:-$(date +%F)}
HPY=$(ls -d $HH/tools/python-*/bin/python3 | sort -V | tail -1)
UV=$(ls -d $HH/tools/uv-*/uv 2>/dev/null | sort -V | tail -1); [ -n "$UV" ] || UV=$(command -v uv)
venv() { python3 -c "import json,glob,os;f=sorted(glob.glob('$HH/installs/*/facts.json'),key=os.path.getmtime)[-1];print(json.load(open(f))['packages']['venv']['environment'])"; }
LOG=$P/update-$D.log; exec > >(tee -a $LOG) 2>&1
echo "#### $(hostname) $(date '+%F %T') hermes update"
BEFORE=$(hermes --version 2>&1 | head -1 | grep -o "v[0-9.]*" | head -1); echo "  before: $(hermes --version 2>&1 | head -1)"

busy() {
  cw=$(grep -ls RUNNING $H/.local/state/claude-runs/*.status 2>/dev/null | grep -v '/instr-' | wc -l)
  kr=$(python3 -c "import sqlite3,os;c=sqlite3.connect('file:'+os.path.expanduser('~/.hermes/kanban.db')+'?mode=ro',uri=True);print(c.execute(\"select count(*) from tasks where status='running'\").fetchone()[0])" 2>/dev/null || echo 0)
  rq=$(systemctl list-units --type=service --no-legend 'hermes-restart-idle*' 'hermes-reboot-idle*' | wc -l)
  [ "$cw" != 0 ] || [ "$kr" != 0 ] || [ "$rq" != 0 ]
}
for i in $(seq 1 90); do busy || break; [ $i = 1 ] && echo "  waiting for idle (coding runs $cw, running cards $kr, queued restarts $rq)"; sleep 30; done
busy && echo "  still busy after 45 min: updating anyway (running work keeps the old code until the restart)" || echo "  idle at $(date +%T)"

# Hold new work while the tree is swapped (17 Dec: cron and card workers that started mid-swap crashed on a mix of old
# and new code). Hermes's own pause (~/.hermes/ESTOP): cron, Kanban dispatch and new chat turns wait, and a chat gets a
# short "paused" notice; work already running carries on. Released once the patch checks ran, or on any exit.
# A pause someone else engaged is left alone.
ESTOP_FILE=$HH/ESTOP; ESTOP_OURS=""
if [ ! -e "$ESTOP_FILE" ]; then
  printf '{"reason": "Hermes update in progress, back in a few minutes", "engaged_at": "%s"}\n' "$(date -u +%FT%TZ)" > "$ESTOP_FILE" \
    && ESTOP_OURS=1 && echo "  new work paused for the swap (ESTOP)"
  trap '[ -n "$ESTOP_OURS" ] && rm -f "$ESTOP_FILE"' EXIT
fi

# 1. record and set the local patches aside
cd $A || exit 1
OLD=$(venv); $UV pip freeze -p $OLD/bin/python > $P/venv-before-$D.txt
git diff > $P/pre-update-$D.diff
B=$P/pre-update-$D-baks; mkdir -p $B
git status --porcelain | awk '/^\?\? .*\.(bak|patched)-/{print $2}' | while read -r f; do mkdir -p "$B/$(dirname $f)"; mv "$f" "$B/$f"; done
git status --porcelain | awk '/^\?\? tests\//{print $2}' | while read -r f; do mkdir -p "$B/$(dirname $f)"; mv "$f" "$B/$f"; done
git diff --name-only | xargs -r git checkout --
echo "  set aside: $(wc -l < $P/pre-update-$D.diff) diff lines; tree clean: $([ -z "$(git status --porcelain | grep -v '^??')" ] && echo yes || echo NO)"

# 2. update (no restart yet)
for try in 1 2 3; do  # GitHub lookups sometimes time out; nothing is applied then, so retry
  hermes update --yes --no-gateway-restart > $P/update-$D-hermes.log 2>&1; rc=$?
  [ $rc = 0 ] && break; grep -q "No update was applied" $P/update-$D-hermes.log || break
  echo "  try $try: nothing applied ($(grep -o 'timed out[^.]*' $P/update-$D-hermes.log | head -1)); retrying in 60 s"; sleep 60
done
echo "  hermes update rc=$rc: $(hermes --version 2>&1 | head -1)"
tail -5 $P/update-$D-hermes.log | sed 's/^/    /'
if [ $rc != 0 ]; then
  echo "UPDATE FAILED; restoring the saved patch diff to the unchanged tree"
  cd $A; git diff --name-only | xargs -r git checkout --
  git apply $P/pre-update-$D.diff && echo "  restored $P/pre-update-$D.diff" || echo "  RESTORE FAILED: apply $P/pre-update-$D.diff by hand"
  exit 1
fi

# 3. venv extras the sync dropped: reinstall at the same versions
NEW=$(venv); $UV pip freeze -p $NEW/bin/python > $P/venv-after-$D.txt
miss=$(python3 - $P/venv-before-$D.txt $P/venv-after-$D.txt <<'PY'
import sys, re
def load(p): return {re.split(r"[=@ ]", l, 1)[0].lower().replace("_", "-"): l.strip() for l in open(p) if l.strip() and not l.startswith("#")}
b, a = load(sys.argv[1]), load(sys.argv[2])
out = [v for k, v in b.items() if k not in a and "==" in v]
print(" ".join(out))
PY
)
if [ -n "$miss" ]; then $UV pip install -q -p $NEW/bin/python --no-deps $miss && echo "  restored venv extras: $miss" || echo "  FAILED to restore venv extras: $miss"; else echo "  venv extras: none dropped"; fi
[ -x $H/agents/src/venv-extras-restore.sh ] && echo "  extras restore: $(bash $H/agents/src/venv-extras-restore.sh 2>&1 | tail -1)"
[ "$OLD" = "$NEW" ] || echo "  venv moved: $NEW"

# 5. re-apply the remaining patches (.patch files first: team-notification edits lines clarify-card-retire also edits)
cd $A
for f in $P/*.patch; do
  case $f in *smart-unattended-approvals.patch) continue;; esac
  if git apply -R --check $f 2>/dev/null; then echo "  $(basename $f): already applied"
  elif git apply $f; then echo "  $(basename $f): applied"; else echo "  $(basename $f): FAILED"; fi
done
# patches that apply only with an exact backup of their target (they refuse a bare run)
BK=$P/pre-update-$D-targets; mkdir -p $BK
withbak() {  # <script> <target relative to $A> [--part X]
  local s=$1 t=$2; shift 2
  cp -p "$A/$t" "$BK/$(echo $t | tr / _)"
  echo "  $s $*: $($HPY $P/$s --backup "$BK/$(echo $t | tr / _)" "$@" 2>&1 | tail -1)"
}
[ -f $P/kanban-approval-wait-apply.py ] && withbak kanban-approval-wait-apply.py approval/gateway_wait.py
[ -f $P/kanban-qa-handback-apply.py ] && withbak kanban-qa-handback-apply.py hermes_cli/kanban_db.py
for f in $P/*-apply.py; do
  case $(basename $f) in kanban-approval-wait-apply.py|kanban-qa-handback-apply.py) continue;; esac
  r=$($HPY $f 2>&1 | tail -1); echo "  $(basename $f): $r"
done
V=$NEW/bin/python
[ -f $P/smart-unattended-test.py ] && echo "  smart-unattended test: $($V $P/smart-unattended-test.py 2>&1 | tail -1)"
echo "  md-as-pdf test: $($V $P/md-as-pdf-apply.py --test 2>&1 | tail -1)"
echo "  wake-only test: $($HPY $P/kanban-wake-only-apply.py --test 2>&1 | tail -1)"
echo "  reschedule test: $($V $P/kanban-reschedule-apply.py --test 2>&1 | tail -1)"
[ -f $P/gateway-external-supervisor-test.py ] && echo "  gateway-supervisor test: $($HPY $P/gateway-external-supervisor-test.py 2>&1 | tail -1)"
[ -f $P/test_team_notification_here.py ] && echo "  team-notification test: $(PYTHONPATH=$A $V $P/test_team_notification_here.py 2>&1 | tail -1)"
ok=0; n=0; bad=""; for f in $P/*-apply.py; do grep -q -e "--check" $f || continue; n=$((n+1)); if $HPY $f --check >/dev/null 2>&1; then ok=$((ok+1)); else bad="$bad $(basename $f)"; fi; done
echo "  patch checks: $ok/$n${bad:+ failing:$bad}"
[ -n "$ESTOP_OURS" ] && rm -f "$ESTOP_FILE" && ESTOP_OURS="" && echo "  new work resumed (ESTOP released)"
for t in md-pdf discord-send; do echo "  $t selftest: $(cd /tmp && $t --selftest 2>&1 | tail -1)"; done

# 6. graceful restart only when every patch check passes; otherwise leave the gateway on the old code and say so
if [ -z "$bad" ] && [ "$ok" = "$n" ]; then
  # --force: the restart must happen. Card workers start from the new files and the old gateway can refuse them (24 Dec,
  # v1.0.8 -> v1.1.0: the restart gave up after an hour of chat turns and 24 cards crashed).
  sudo -n systemd-run --unit hermes-restart-idle --collect $H/.local/bin/hermes-restart-idle --webui --max-wait 1800 --max-wait-kanban 1800 --force 2>&1 | tail -1 | sed 's/^/  /'
  restart="Restart queued (hermes-restart-idle; waits up to 30 min for running work, then restarts anyway)."
else
  echo "  NOT restarting: patch checks $ok/$n (failing:$bad). Port them, then queue hermes-restart-idle --force soon: new cards may crash until the gateway runs the new version."
  restart="NOT restarted: patch checks $ok/$n, failing:$bad."
fi
printf '%s
' "" "- $D $(date +%H:%M) (owner: update Hermes on every machine): Hermes $BEFORE -> $(hermes --version 2>&1 | head -1 | grep -o 'v[0-9.]*' | head -1). Patch diff saved at $P/pre-update-$D.diff, tree reset, hermes update --yes --no-gateway-restart (log $P/update-$D-hermes.log), venv extras restored (${miss:-none}), patches re-applied ($ok/$n checks pass${bad:+, failing:$bad}; log $LOG). $restart" >> $H/agents/ADMIN-CHANGES.md
echo "  done $(date +%T)"
