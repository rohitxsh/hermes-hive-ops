#!/bin/bash
# Daily self-check (Hermes cron "self-check", no model). Silent when healthy; otherwise one line per problem, which
# the job posts to ADMIN_DELIVER. Covers what this kit adds on top of vanilla Hermes.
H="$HOME/.hermes"; p=()
HPY=$(ls -d "$H"/tools/python-*/bin/python3 2>/dev/null | sort -V | tail -1)
KIT_PATCHES="$HOME/agents/src/hermes-local-patches"

# gateway service (when it runs under systemd)
if systemctl list-unit-files 'agent-worker@.service' >/dev/null 2>&1 && systemctl cat agent-worker@hermes >/dev/null 2>&1; then
  [ "$(systemctl is-active agent-worker@hermes)" = active ] || p+=("gateway service agent-worker@hermes is not active")
  # every other enabled agent-worker@ service (dashboard, camofox, vaultwarden, ...) must be running too
  for u in $(ls /etc/systemd/system/multi-user.target.wants/ 2>/dev/null | sed -n 's/^agent-worker@\(.*\)\.service$/\1/p'); do
    [ "$u" = hermes ] || systemctl is-active -q "agent-worker@$u" || p+=("agent-worker@$u is $(systemctl is-active "agent-worker@$u") (enabled service not running)")
  done
fi
# failed systemd units, user and system: a timer whose service keeps failing is otherwise silent (a runner-tier
# timer failed every 5 minutes unnoticed). Expected ones go in ~/agents/failed-ok.txt: unit name, then why.
fok=$(grep -v '^#' "$HOME/agents/failed-ok.txt" 2>/dev/null | awk '{print $1}')
for u in $( { XDG_RUNTIME_DIR="/run/user/$(id -u)" systemctl --user --failed --no-legend --plain 2>/dev/null
              systemctl --failed --no-legend --plain 2>/dev/null; } | awk '{print $1}'); do
  grep -qxF "$u" <<<"$fok" || p+=("systemd unit $u has failed (see its journal): fix it, or list it in ~/agents/failed-ok.txt with the reason")
done
# coding CLIs still logged in (the fallback coding CLI fails silently otherwise)
for c in claude codex; do  # a link left dangling (an npm prune removed the package) used to skip the check silently
  [ -L "$HOME/.local/bin/$c" ] && [ ! -e "$HOME/.local/bin/$c" ] && p+=("$c CLI link is broken (package removed?): reinstall it, e.g. setup/devtools/install-devtools.sh $c")
done
for c in "$HOME"/.local/bin/*; do  # an install can copy a tool without its mode
  [ -f "$c" ] && [ ! -x "$c" ] && p+=("the command ${c##*/} is not executable, so nothing can run it: chmod +x $(readlink -f "$c")")
done
# Google Cloud and Firebase CLIs: once an agent account is signed in, a login that stops working is a problem.
if command -v gcloud >/dev/null && [ -s "$HOME/.config/gcloud/credentials.db" ]; then
  timeout 60 gcloud auth print-access-token >/dev/null 2>&1 \
    || p+=("Google Cloud CLI sign-in stopped working: the owner re-runs gcloud auth login $(gcloud config get-value account 2>/dev/null) --no-launch-browser --update-adc")
  # the CLI writes its commands' output, new keys included, into its own log: keep file logging off
  [ "$(timeout 30 gcloud config get core/disable_file_logging 2>/dev/null)" = "true" ] \
    || p+=("Google Cloud CLI file logging is on, so commands that create keys can write them to ~/.config/gcloud/logs: run gcloud config set core/disable_file_logging true in every configuration")
fi
if [ -x "$HOME/.local/bin/firebase" ] && [ -s "$HOME/.config/configstore/firebase-tools.json" ] && grep -q '"refresh_token"' "$HOME/.config/configstore/firebase-tools.json"; then
  timeout 90 "$HOME/.local/bin/firebase" projects:list >/dev/null 2>&1 \
    || p+=("Firebase CLI sign-in stopped working: the owner re-runs firebase login --reauth --no-localhost")
fi
# deno runs the Supabase Edge Function tests in prechecks (CI does not install it)
[ -x "$HOME/.local/bin/supabase" ] && ! command -v deno >/dev/null && [ ! -x "$HOME/.local/bin/deno" ] && p+=("deno missing: Edge Function prechecks refuse with missing-deno; run setup/devtools/install-devtools.sh deno in the ops kit")
[ -x "$HOME/.local/bin/codex" ] && { "$HOME/.local/bin/codex" login status 2>&1 | grep -q "Logged in" || p+=("Codex CLI is not logged in: run codex login --device-auth"); }
# local Hermes patches (a hermes update can drop them)
for f in "$KIT_PATCHES"/*-apply.py; do
  [ -f "$f" ] && grep -q -e "--check" "$f" || continue   # only patches with a report-only mode; others would re-apply (either quote style: a grep for one style skipped some patches)
  (cd /tmp && "$HPY" "$f" --check >/dev/null 2>&1) || p+=("Hermes patch $(basename "$f") is missing (hermes update?): re-run setup/install.sh --steps patches, then restart the gateway when idle")
done
# Every config.yaml must parse the way Hermes reads it (duplicate keys refused), or Hermes runs that profile on default
# settings: no approvals policy, no fallbacks (an appended `prompt_caching:` beside an inline `prompt_caching: {}`).
while IFS= read -r line; do [ -n "$line" ] && p+=("$line"); done < <(/usr/bin/python3 - "$H" 2>&1 <<'PY'
import glob, sys, yaml
class Strict(yaml.SafeLoader):
    pass
def mapping(loader, node, deep=False):
    seen = set()
    for k, _ in node.value:
        key = loader.construct_object(k)
        if key in seen:
            raise ValueError(f"duplicate key {key!r} at line {k.start_mark.line + 1}")
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep)
Strict.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)
for f in [sys.argv[1] + "/config.yaml"] + sorted(glob.glob(sys.argv[1] + "/profiles/*/config.yaml")):
    try:
        yaml.load(open(f), Strict)
    except Exception as e:
        print(f"{f} does not load in Hermes ({str(e).splitlines()[0][:120]}): that profile runs on default settings until it is fixed (hermes config check)")
PY
)
# Catalog plugins behind the catalog's pin (plugin auto-update stays off, so nothing installs them by itself). Names in
# ~/agents/plugin-holds (one per line, `#` comments) are left where they are on purpose and not reported; `name@<8-character
# pin>` skips only that version (reviewed and not wanted), so the next one is reported again.
while IFS= read -r line; do [ -n "$line" ] && p+=("$line"); done < <(/usr/bin/python3 - "$H" "$HOME/agents/plugin-holds" 2>&1 <<'PY'
import datetime, glob, json, os, sys
if datetime.date.today().isoweekday() != 6:   # Saturdays only: pins move almost daily, and each report costs an agent run
    sys.exit()
home, holds_file = sys.argv[1], sys.argv[2]
try:
    cat = json.load(open(f"{home}/cache/plugin-catalog.json"))
except (OSError, ValueError):
    sys.exit()
items = cat if isinstance(cat, list) else next((v for v in cat.values() if isinstance(v, list)), [])
pins = {e["name"]: e.get("sha") for e in items if isinstance(e, dict) and e.get("name") and e.get("sha")}
holds = set()
if os.path.exists(holds_file):
    holds = {l.split("#")[0].strip() for l in open(holds_file)} - {""}
behind = {}
for rec in glob.glob(f"{home}/plugins/*/.hermes-catalog.json") + glob.glob(f"{home}/profiles/*/plugins/*/.hermes-catalog.json"):
    try:
        d = json.load(open(rec))
    except (OSError, ValueError):
        continue
    name, dirname = d.get("catalog_name"), os.path.basename(os.path.dirname(rec))
    if name in pins and d.get("sha") != pins[name] and not holds & {name, dirname, f"{dirname}@{pins[name][:8]}"}:
        prof = rec.split("/profiles/")[1].split("/")[0] if "/profiles/" in rec else "default"
        behind.setdefault((dirname, pins[name][:8]), []).append(prof)
for (n, pin), profs in sorted(behind.items()):
    print(f"plugin {n} is behind the catalog in {len(profs)} profile(s) ({', '.join(sorted(profs)[:4])}{' ...' if len(profs) > 4 else ''}): "
          f"hermes -p <profile> plugins update {n}, or add {n}@{pin} to ~/agents/plugin-holds to skip this version only, {n} to skip all")
PY
)
# Grown skills: agents append lessons to skills they use, and a skill is re-read in full on every load
# and carried through the rest of that run. Four team skills had grown to 60-100k chars. Report agent-maintained
# SKILL.md files over 30k chars (bundled copies identical to Hermes's own are skipped; ~/agents/skill-size-holds lists
# vendor or unused skills to leave alone). Fix: skill-split / bullet-index (hermes-hive-ops tools/skill-split).
while IFS= read -r line; do [ -n "$line" ] && p+=("$line"); done < <(/usr/bin/python3 - <<'PY' 2>/dev/null
import filecmp, glob, os
H = os.path.expanduser("~")
holds = set()
try:
    holds = {l.split("#")[0].strip() for l in open(f"{H}/agents/skill-size-holds") if l.split("#")[0].strip()}
except OSError:
    pass
seen = set()
for f in glob.glob(f"{H}/.hermes/skills/**/SKILL.md", recursive=True) + glob.glob(f"{H}/.hermes/profiles/*/skills/**/SKILL.md", recursive=True) + glob.glob(f"{H}/agents/shared-skills*/**/SKILL.md", recursive=True):
    if "/.archive/" in f or "/.hub/" in f or os.path.getsize(f) <= 30000:
        continue
    name = os.path.basename(os.path.dirname(f))
    if name in holds:
        continue
    rel = f.split("/skills/", 1)[-1]
    bundled = f"{H}/.hermes/hermes-agent/skills/{rel}"
    if os.path.exists(bundled) and filecmp.cmp(f, bundled, shallow=False):
        continue
    key = (name, os.path.getsize(f))
    if key in seen:
        continue
    seen.add(key)
    print(f"skill {name} has grown to {os.path.getsize(f) // 1000}k chars ({f.replace(H, '~')}): every load re-reads it in full; move its case notes into references/ files with skill-split, or add the name to ~/agents/skill-size-holds")
PY
)
# Approval checks need a fallback: a profile whose model chain has a fallback but whose
# auxiliary.approval.fallback_chain is empty can't check commands while its main provider is used up, so they stall.
# One profile lost its list for 9 days after a CLI config write. The `random` profile is left alone.
while IFS= read -r line; do [ -n "$line" ] && p+=("$line"); done < <(/usr/bin/python3 - <<'PY' 2>/dev/null
import glob, os, yaml
H = os.path.expanduser("~/.hermes")
for f in [f"{H}/config.yaml"] + sorted(glob.glob(f"{H}/profiles/*/config.yaml")):
    name = "default" if f == f"{H}/config.yaml" else f.split("/")[-2]
    if name == "random":
        continue
    try:
        c = yaml.safe_load(open(f)) or {}
    except Exception:
        continue  # the strict YAML check above reports unreadable configs
    approval = ((c.get("auxiliary") or {}).get("approval") or {})
    if c.get("fallback_providers") and not (approval.get("fallback_chain") or approval.get("fallback_providers")):
        print(f"profile {name}: approval checks have no fallback (auxiliary.approval.fallback_chain is empty) while its "
              "model chain has one, so commands needing a check stall when the main provider is used up; copy the list "
              "from a sibling profile")
    # subagent tiers too: the same config write emptied one profile's delegation fallbacks
    tiers = (((c.get("delegation") or {}).get("backends") or {}).get("model_map") or {}).get("options") or []
    empty = [t.get("name", "?") for t in tiers if isinstance(t, dict) and not t.get("fallback_providers")]
    if c.get("fallback_providers") and empty:
        print(f"profile {name}: subagent tiers {', '.join(empty)} have no fallback_providers while its model chain has "
              "one, so delegate_task fails when the main provider is used up; copy them from a sibling profile")
PY
)
# outbound-guard enabled in every profile
for d in "$H" "$H"/profiles/*; do
  [ -f "$d/config.yaml" ] || continue
  { [ -f "$d/plugins/outbound-guard/__init__.py" ] && grep -q "outbound-guard" "$d/config.yaml"; } || p+=("outbound-guard missing or not enabled in $d")
  { [ -f "$d/plugins/ops-core/__init__.py" ] && grep -q "ops-core" "$d/config.yaml"; } || p+=("ops-core missing or not enabled in $d")
  # Hermes keeps only the head and tail of a context file over its limit (6% of the model's window unless
  # context_file_max_chars is set): a SOUL that outgrows it silently loses the middle of its rules.
  lim=$(awk -F': *' '/^context_file_max_chars:/ {print $2+0}' "$d/config.yaml"); sz=$(wc -c < "$d/SOUL.md" 2>/dev/null || echo 0)
  # superseded "block to wait" wording: waits use kanban_schedule (a repeated block drops the card to triage)
  grep -qE 'block your Kanban card with the full PR URL|never end a run without `kanban_complete`, `kanban_block` or|\(waiting for a person, a decision or a quota reset\), block it|block (it|the task) (for|asking) |hermes kanban request-changes' "$d/SOUL.md" 2>/dev/null \
    && p+=("SOUL.md in $d has the superseded 'block to wait' instruction: fix its source (waits use kanban_schedule) and rebuild")
  [ "$sz" -le "${lim:-65280}" ] || p+=("SOUL.md in $d is $sz chars, over its ${lim:-65280}-char limit: runs on smaller-window models drop the middle of the rules (set context_file_max_chars in its config.yaml, or trim)")
  [ "$sz" -gt "${lim:-65280}" ] || [ $((sz * 100)) -lt $((${lim:-65280} * 95)) ] || p+=("SOUL.md in $d is $sz chars, within 5% of its ${lim:-65280}-char limit: raise context_file_max_chars in its config.yaml (or trim) before it overflows and Hermes drops the middle of the rules")
done
# an empty kanban.db in a board folder (a tool opened the wrong board path) makes Hermes read a board with no tables:
# finished cards' workspace cleanup then logs "Cannot read board db ... no such table: tasks" for every card
for b in "$HOME"/.hermes/kanban/boards/*/kanban.db; do [ -f "$b" ] && [ ! -s "$b" ] && p+=("empty Kanban board database $b (0 bytes): move it out of the boards folder; Hermes reads it as a board and cleanup fails"); done
# kit drift: a kit tool edited here after the kit's last change to it is an in-place fix that never reached the
# kit, and the next kit deploy would overwrite it; merge it into the kit, or list it in ~/agents/kit-drift-ok if it is local
K="$HOME/hermes-hive-ops"
if [ -d "$K/.git" ]; then
  # After a rewritten kit history the copy can't fast-forward: it then stayed old without a word, and current tools
  # were reported as drift. Move it when every commit here is also upstream; otherwise say so.
  if timeout 20 git -C "$K" fetch -q origin 2>/dev/null && ! git -C "$K" merge -q --ff-only origin/main >/dev/null 2>&1; then
    if [ -z "$(git -C "$K" status --porcelain -uno)" ] && ! git -C "$K" cherry origin/main HEAD | grep -q '^+'; then
      git -C "$K" reset -q --hard origin/main
    else p+=("$K has its own edits or commits and no longer follows the kit, so drift reports here are unreliable: keep the change as a \"kit pending\" line in HANDOFF.md plus the installed tool, then reset the copy to origin/main"); fi
  fi
  kd=""
  for f in "$K"/tools/*/*; do
    [ -f "$f" ] || continue; t=${f#"$K"/tools/}; i="$HOME/agents/src/$t"
    { [ -f "$i" ] && ! cmp -s "$f" "$i"; } || continue
    grep -qxF "$t" "$HOME/agents/kit-drift-ok" 2>/dev/null && continue
    # "<path> <sha256>": exactly this version is queued for the kit in HANDOFF.md; any further edit is reported again
    grep -qxF "$t $(sha256sum < "$i" | cut -d' ' -f1)" "$HOME/agents/kit-drift-ok" 2>/dev/null && continue
    kt=$(git -C "$K" log -1 --format=%ct -- "tools/$t"); [ -n "$kt" ] && [ "$(stat -c %Y "$i")" -gt "$kt" ] && kd="$kd $t"
  done
  [ -n "$kd" ] && p+=("kit tools changed here after the kit's last change to them:$kd (merge the fix into the kit, or add the path to ~/agents/kit-drift-ok if it is local on purpose)")
fi
# kernel pin: GRUB_DEFAULT=saved holds one kernel (after a bad update, say); a newer kernel then installs with
# its security fixes but never boots. Warn once a newer one is installed so it gets tested and the pin moved.
if [ -f /etc/default/grub.d/90-kernel-pin.cfg ]; then
  kpin=$(grub-editenv list 2>/dev/null | sed -n 's/^saved_entry=.*gnulinux-\([0-9][0-9.]*-[0-9]*\)-generic.*/\1/p')
  knew=$(ls /boot/vmlinuz-*-generic 2>/dev/null | sed 's#.*/vmlinuz-##; s#-generic$##' | sort -V | tail -1)
  # a trial boot of that newer kernel: quiet for its first 48 h, then it warns again until the pin is moved
  ktrial=""; [ "$(uname -r)" = "$knew-generic" ] && [ "$(cut -d. -f1 /proc/uptime)" -lt 172800 ] && ktrial=1
  [ -z "$ktrial" ] && [ -n "$kpin" ] && [ -n "$knew" ] && [ "$knew" != "$kpin" ] && [ "$(printf '%s\n%s\n' "$kpin" "$knew" | sort -V | tail -1)" = "$knew" ] \
    && p+=("kernel $knew is installed but GRUB stays pinned to $kpin (/etc/default/grub.d/90-kernel-pin.cfg): move the pin to it (grub-set-default), reboot at 03:00 with hermes-restart-idle --reboot, then check dmesg for an oops")
fi
# orphaned approved PRs: approved, mergeable and idle for 12 h with no open card naming them; the author and QA
# cards had finished, so no approval wake reached anyone. ~/agents/pr-owners lists the GitHub owners to watch, one per line
if [ -s "$HOME/agents/pr-owners" ] && command -v gh >/dev/null; then
  op=""; cut12=$(date -u -d "-12 hours" +%FT%TZ)
  while read -r o; do
    [ -n "$o" ] || continue
    while read -r repo n upd; do
      [[ "$upd" < "$cut12" ]] || continue
      [ "$(timeout 30 gh pr view "$n" -R "$repo" --json mergeStateStatus --jq .mergeStateStatus 2>/dev/null)" = CLEAN ] || continue
      live=$(sqlite3 -readonly "$HOME/.hermes/kanban.db" "select count(*) from tasks where status not in ('done','archived') and (title like '%#$n%' or body like '%#$n%')" 2>/dev/null)
      [ "${live:-0}" = 0 ] && op="$op ${repo#*/}#$n"
    done < <(timeout 60 gh search prs --owner "$o" --state open --review approved --draft=false --json repository,number,updatedAt \
               --jq '.[] | "\(.repository.nameWithOwner) \(.number) \(.updatedAt)"' 2>/dev/null)
  done < "$HOME/agents/pr-owners"
  [ -n "$op" ] && p+=("approved, mergeable PRs idle 12 h+ with no open card:$op (create a card for the merging role, or merge if it is release-gating)")
fi
# a local Supabase test stack left running holds about 1 GB and blocks the next test run (one per VM)
# every stack is checked, not only the newest; one whose folder names a card (t_xxxxxxxx) that is running now is in use, up to 12 h
while IFS='|' read -r c w; do
  [ -n "$c" ] || continue
  h=$(( ($(date +%s) - $(date -d "$(cut -d" " -f1,2 <<<"$c")" +%s)) / 3600 )); [ "$h" -ge 3 ] || continue
  t=$(grep -oE 't_[0-9a-f]{8}' <<<"$w" | head -1)
  [ -n "$t" ] && [ "$h" -lt 12 ] && [ "$(sqlite3 -readonly "$HOME/.hermes/kanban.db" "select status from tasks where id='$t'" 2>/dev/null)" = running ] && continue
  p+=("a local Supabase stack running for over 3 h (forgotten?): local-supabase stop <its repo dir>, or docker ps to find it"); break
done < <(docker ps --filter name=supabase_db_ --format '{{.CreatedAt}}|{{.Label "com.supabase.cli.workdir"}}' 2>/dev/null)
# A plugin copy with a LOCAL-EDITS note keeps its own version; "keeps: <text>" lines are checked (a deploy overwrote one).
for f in "$HOME"/.hermes/profiles/*/plugins/*/LOCAL-EDITS; do [ -f "$f" ] || continue; while IFS= read -r t; do grep -qF -- "$t" "${f%/*}/__init__.py" || p+=("local edit lost in ${f%/*}/__init__.py ('$t'): restore it from the nightly backup"); done < <(sed -n 's/^keeps: //p' "$f"); done
# Every profile runs its own copy of a kit plugin: an update of the default's copy alone leaves the others on the old code.
stale=$(for r in "$HOME"/.hermes/plugins/*/; do n=$(basename "$r"); [ -d "$HOME/hermes-hive-ops/plugins/$n" ] || continue
  for d in "$HOME"/.hermes/profiles/*/plugins/"$n"; do
    [ -d "$d" ] && [ ! -f "$d/LOCAL-EDITS" ] || continue
    for f in "$r"*.py; do [ ! -f "$d/${f##*/}" ] || cmp -s "$f" "$d/${f##*/}" || { a=${d%/plugins/*}; echo "$n in ${a##*/}"; break; }; done
  done; done | paste -sd ',' | sed 's/,/, /g')
[ -n "$stale" ] && p+=("plugin copies older or different than the default profile's: $stale. Copy the .py files from ~/.hermes/plugins/<name>/ (a deliberate difference gets a LOCAL-EDITS note in that folder), then restart when idle")
# "kit-sha256: <hash>" in that note is the kit version last merged by hand: installs skip these copies, so a kit fix can miss one
for f in "$HOME"/.hermes/profiles/*/plugins/*/LOCAL-EDITS; do
  [ -f "$f" ] || continue; d=$(basename "${f%/*}"); k="$HOME/hermes-hive-ops/plugins/$d/__init__.py"; [ -f "$k" ] || continue
  s=$(sha256sum < "$k" | cut -c1-64); grep -qxF "kit-sha256: $s" "$f" || p+=("${f%/*} has local edits and is behind the kit: merge ~/hermes-hive-ops/plugins/$d/__init__.py by hand, test it, then put 'kit-sha256: $s' in its LOCAL-EDITS")
done
# shared SOUL rules (ops-core): a SOUL rebuilt or edited by hand drops or changes the managed block
out=$("$HOME/.local/bin/hermes" ops-rules check 2>/dev/null | tail -1)
case "$out" in "would update 0 SOUL(s)"|"") ;; *) p+=("shared SOUL rules out of date ($out): run hermes ops-rules apply");; esac
# scheduled jobs failing in any profile
while IFS= read -r line; do [ -n "$line" ] && p+=("$line"); done < <(/usr/bin/python3 - <<'PY'   # system python: PyYAML-free, and a bare python3 under cron can be Hermes's own
import datetime, glob, json, os
H = os.path.expanduser("~/.hermes")
def recent(at):   # a weekly job keeps its old status for days: after 48 h a missed report is history
    try: return (datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat(at)).total_seconds() < 48 * 3600
    except (TypeError, ValueError): return True
for jf in [f"{H}/cron/jobs.json"] + glob.glob(f"{H}/profiles/*/cron/jobs.json"):
    prof = "default" if jf.startswith(f"{H}/cron") else jf.split("/")[-3]
    d = json.load(open(jf)); d = d["jobs"] if isinstance(d, dict) else d
    for j in d:
        if j.get("name") == "self-check":   # its own failure reaches the issue digest as a failed job; listing it here repeats it every day
            continue
        # one failed run is the issue digest's to report; from two in a row it is a check failure too
        if j.get("enabled", True) and j.get("state") != "paused" and (j.get("failure_streak") or 0) > 1:
            print(f"{prof}: scheduled job '{j['name']}' ({j['id']}) failing: {j.get('last_status')}, {j['failure_streak']} in a row")
        elif j.get("enabled", True) and j.get("state") != "paused" and j.get("last_status") == "blocked_config":
            print(f"{prof}: scheduled job '{j['name']}' ({j['id']}) last run blocked_config: {str(j.get('last_error') or '')[:200]}")
        elif j.get("enabled", True) and j.get("state") != "paused" and j.get("last_status") == "delivery_failed" and recent(j.get("last_run_at")):
            # the run worked but nobody got its output; Hermes leaves failure_streak at 0 for this
            print(f"{prof}: scheduled job '{j['name']}' ({j['id']}) ran but its report was not delivered: "
                  f"{str(j.get('last_delivery_error') or '')[:160]}; once the chat works, send the saved report from "
                  f"{os.path.dirname(jf)}/output/{j['id']}/ with discord-send")
PY
)
# Supabase connector target: every profile's Supabase MCP project_ref must be the one in
# ~/agents/supabase-ref.txt (the database agents may use), so none of them
# reaches another one, such as production, by mistake.
if [ -s "$HOME/agents/supabase-ref.txt" ]; then
  want=$(tr -dc 'a-z' < "$HOME/agents/supabase-ref.txt")
  for c in "$HOME"/.hermes/config.yaml "$HOME"/.hermes/profiles/*/config.yaml; do
    for ref in $(grep -o 'mcp\.supabase\.com/mcp?project_ref=[a-z]*' "$c" 2>/dev/null | sed 's/.*=//'); do
      [ "$ref" = "$want" ] || p+=("Supabase connector in ${c#"$HOME"/} points at project $ref, not the expected $want (~/agents/supabase-ref.txt): fix the project_ref in its mcp url before anyone uses it")
    done
  done
fi
scheduled_copy_matches() {
  cmp -s "$1" "$2" && return 0
  # The exact wrapper setup/install.sh writes (runs the source in place), and nothing looser than that.
  local w
  case "$1" in
    *.sh) w=$(printf '#!/bin/sh\n# wrapper: runs the source in place (setup/install.sh)\nexec bash %s "$@"\n' "$2") ;;
    *) w=$(printf '#!/usr/bin/env python3\n# wrapper: runs the source in place (setup/install.sh)\nimport runpy, sys\nsys.argv[0] = %s\nrunpy.run_path(sys.argv[0], run_name="__main__")\n' "'$2'") ;;
  esac
  [ -x "$1" ] && [ ! -L "$1" ] && [ "$(cat "$1")" = "$w" ] && return 0
  return 1
}
# scheduled copies: cron runs ~/.hermes/scripts/<name> (and a profile's own scripts/), so a tool updated only in
# ~/agents/src leaves old code live. Matches <name> or, for <name>.py, ~/agents/src/*/<name> without the extension.
for f in "$HOME"/.hermes/scripts/* "$HOME"/.hermes/profiles/*/scripts/*; do
  [ -f "$f" ] && [ ! -L "$f" ] || continue
  n=$(basename "$f")
  case "$n" in *.bak*|*.orig|*~) continue;; esac  # backups left beside a fix are not scheduled
  for s in "$HOME"/agents/src/*/"$n" "$HOME"/agents/src/*/"${n%.py}"; do
    [ -f "$s" ] || continue
    case "$n" in *.py) ;; *) [ "$(basename "$s")" = "$n" ] || continue;; esac
    scheduled_copy_matches "$f" "$s" || p+=("scheduled copy ~/${f#"$HOME"/} differs from ~/${s#"$HOME"/}: diff them; if the copy has a fix the source lacks, put it in the source and add a 'kit pending:' line to HANDOFF.md; then replace the copy with a wrapper that runs the source in place (as setup/install.sh writes them), never a fresh copy")
    break
  done
done
# command copies: a tool copied (not linked) into ~/.local/bin keeps old code when only ~/agents/src is updated
for b in "$HOME"/.local/bin/*; do
  [ -f "$b" ] && [ ! -L "$b" ] || continue
  case "$b" in *.bak-[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]) continue ;; esac   # dated rollback copies
  for s in "$HOME"/agents/src/*/"$(basename "$b")"; do
    [ -f "$s" ] && ! cmp -s "$b" "$s" && p+=("command ~/.local/bin/$(basename "$b") differs from ~/${s#"$HOME"/}: diff them; if the copy has a fix the source lacks, put it in the source first; then replace the copy with a link: ln -sf the source over it, never a fresh copy")
  done
done
# kit plugins in every profile (profiles made after install lacked token-usage, so `tokens` did not answer there);
# a deliberate gap goes in ~/agents/plugin-profile-skips as "<profile> <plugin>"
pgap=$(python3 - <<'PY' 2>/dev/null
import os, yaml
H = os.path.expanduser("~/.hermes"); K = os.path.expanduser("~/hermes-hive-ops/plugins")
try:
    kit = set(os.listdir(K))
except OSError:
    kit = set()
def en(c):
    try:
        return set(((yaml.safe_load(open(c)) or {}).get("plugins") or {}).get("enabled") or [])
    except Exception:
        return set()
skips = set()
try:
    skips = {tuple(l.split()[:2]) for l in open(os.path.expanduser("~/agents/plugin-profile-skips")) if l.strip() and not l.startswith("#")}
except OSError:
    pass
want = en(f"{H}/config.yaml") & kit
out = []
for p in sorted(os.listdir(f"{H}/profiles")):
    c = f"{H}/profiles/{p}/config.yaml"
    if p.startswith(".") or p == "random" or not os.path.isfile(c):
        continue
    gap = sorted(n for n in want - en(c) if (p, n) not in skips)
    if gap:
        out.append(f"{p}: {', '.join(gap)}")
print("; ".join(out))
PY
)
[ -n "$pgap" ] && p+=("kit plugins enabled in the default profile are missing in $pgap: copy ~/.hermes/plugins/<name> into that profile's plugins/ and run hermes -p <profile> plugins enable <name>, or list a deliberate gap in ~/agents/plugin-profile-skips")
# private files stay private
find "$HOME/.hermes" -maxdepth 4 -name '*.db' -type f -perm /077 -exec chmod 600 {} + 2>/dev/null   # Hermes creates some with your umask
loose=$( { find "$HOME/agents/backups" "$HOME/hermes-backups" "$HOME/.config/gcloud" "$HOME/archive" -maxdepth 0 -perm /077 2>/dev/null
           find "$HOME/.hermes" -maxdepth 4 \( -name '*.db' -o -name '.env' -o -name '*.env' \) -type f -perm /077 2>/dev/null
           find "$HOME/agents/src" -maxdepth 3 -name '*.env' -type f -perm /077 2>/dev/null; } | wc -l)
[ "${loose:-0}" -gt 0 ] && p+=("$loose private files or folders (backups, gcloud logs, databases, .env files) are readable by group or others: chmod 700 those folders (~/agents/backups, ~/hermes-backups, ~/.config/gcloud, ~/archive) and chmod 600 the .db/.env files")
# shared MCP sign-ins: Hermes v1.0.7 binds a stored OAuth token to the exact server URL, so profiles that share
# ~/.hermes/shared-mcp-tokens must use the same URL for a server; a different one (e.g. without read_only) loses its tools
mcpdiff=$(python3 - <<'PY' 2>/dev/null
import os, yaml, glob
H = os.path.expanduser("~/.hermes"); shared = os.path.realpath(f"{H}/shared-mcp-tokens")
urls = {}
for home in [H] + sorted(glob.glob(f"{H}/profiles/*")):
    if home != H and os.path.basename(home).startswith("."):
        continue
    tok = os.path.join(home, "mcp-tokens")
    if not (os.path.islink(tok) and os.path.realpath(tok) == shared):
        continue
    try:
        c = yaml.safe_load(open(os.path.join(home, "config.yaml"))) or {}
    except Exception:
        continue
    for name, s in (c.get("mcp_servers") or {}).items():
        if isinstance(s, dict) and s.get("auth") == "oauth" and s.get("url") and s.get("enabled", True) is not False:
            urls.setdefault(name, {}).setdefault(s["url"], []).append(os.path.basename(home) if home != H else "default")
print("; ".join(f"{n}: " + " vs ".join(f"{u} ({len(p)} profiles: {', '.join(p[:3])})" for u, p in m.items()) for n, m in urls.items() if len(m) > 1))
PY
)
[ -n "$mcpdiff" ] && p+=("profiles sharing ~/.hermes/shared-mcp-tokens use different URLs for an OAuth MCP server, so some of them lose their sign-in: $mcpdiff. Use one URL per server for all sharing profiles, or give the odd profile its own mcp-tokens folder and sign it in")
# disk space
use=$(df --output=pcent "$HOME" | tail -1 | tr -dc 0-9); [ "${use:-0}" -ge 85 ] && p+=("home filesystem is ${use}% full")
# /tmp is a RAM tmpfs with a per-user quota on some VMs: a stale 2.3 GB SDK copy there stopped tests with errno 122
t=$(df --output=pcent /tmp 2>/dev/null | tail -1 | tr -dc 0-9); [ "${t:-0}" -ge 70 ] && p+=("/tmp is ${t}% full (RAM, per-user quota on some VMs): move large scratch to ~/work/tmp")
# Report only unresolved approval waits tied to an active, admitted Kanban run (read-only; never prints prompts)
if ka=$(/usr/bin/python3 "$HOME/agents/src/approval-notify/kanban-approval-health.py"); then
  [ -z "$ka" ] || p+=("$ka")
else
  p+=("Kanban approval wait health check could not read the approval queue or board")
fi
# paused jobs: an outage pauses failing jobs and their issues close as "job paused", so nobody resumed them
pj=$(python3 - <<'PY'
import glob, json, os
H = os.path.expanduser("~")
ok = set()
try:
    ok = {l.split()[0] for l in open(f"{H}/agents/paused-ok.txt") if l.strip() and not l.startswith("#")}
except OSError:
    pass
try:  # the quota guard pauses jobs itself and resumes them when the limit resets
    ok |= {v.get("id") for v in json.load(open(f"{H}/.hermes/quota-guard.json")).get("paused", {}).values()}
except (OSError, ValueError, AttributeError):
    pass
def auto_off(jobs_file):
    try:
        return json.load(open(os.path.join(os.path.dirname(os.path.dirname(jobs_file)), "auto-mode.json"))).get("enabled") is False
    except (OSError, ValueError, AttributeError):
        return False
out = []
for f in [f"{H}/.hermes/cron/jobs.json"] + glob.glob(f"{H}/.hermes/profiles/*/cron/jobs.json"):
    try:
        js = json.load(open(f)); js = js.get("jobs", js) if isinstance(js, dict) else js
    except (OSError, ValueError):
        continue
    for j in js:
        if j.get("name") == "Auto mode" and auto_off(f):  # `automode off` pauses this job on purpose
            continue
        if j.get("state") == "paused" and j.get("id") not in ok:
            out.append(f"{f.split('/')[-3].replace('.hermes', 'default')} {j.get('id')} '{(j.get('name') or '')[:40]}'")
print("; ".join(out))
PY
)
[ -n "$pj" ] && p+=("paused jobs not listed in ~/agents/paused-ok.txt: $pj. Resume each once its cause is fixed, or list it there with the reason")
# fast growth is the early warning (the 85% line comes too late): workspace-clean samples disk use every 6 h
wc="$HOME/agents/src/workspace-clean/workspace-clean.py"; [ -f "$wc" ] && { g=$(python3 "$wc" --growth 2>/dev/null); [ -z "$g" ] || p+=("$g"); }
# browser tools, chart export and Flutter tests launch Chrome through hermes-chrome (newest ~/.hermes/tools/chromium-*)
[ -x "$HOME/.local/bin/hermes-chrome" ] && ! "$HOME/.local/bin/hermes-chrome" --version >/dev/null 2>&1 && p+=("hermes-chrome finds no working Chrome for Testing under ~/.hermes/tools: browser tools, chart PNG export and Flutter web tests fail")
# sealed credentials a service loads must exist: a deleted one stops that service at its next start
for n in $(sed -n "s/^LoadCredentialEncrypted=\([^:]*\).*/\1/p" /etc/systemd/system/*.service.d/*.conf 2>/dev/null | sort -u); do
  sudo -n test -e "/etc/credstore.encrypted/$n" 2>/dev/null || p+=("credential $n is loaded by a systemd unit but /etc/credstore.encrypted/$n is missing: that service fails at its next start; re-seal it or drop it from the unit and its run script")
done
# kernel faults: after a kernel oops the machine can run on while writes no longer reach the disk
# ("traps: name[pid] general protection fault" is one program crashing, e.g. a linter, not the kernel)
k=$(journalctl -k -b 0 --no-pager -o short-iso 2>/dev/null | grep -vE "kernel: traps: [^ ]+\[[0-9]+\] " | grep -E "Oops:|BUG:|general protection fault|blocked for more than|Kernel panic" | head -1 | cut -c1-140)
[ -n "$k" ] && p+=("kernel fault this boot: $k. The kernel may be degraded and writes may not reach disk: run sync now, then reboot gracefully soon")
# an interrupted interactive plugin update leaves .repin-preview-* in a plugins folder, and Hermes loads it as an extra plugin
rp=$(find "$HOME/.hermes/plugins" "$HOME"/.hermes/profiles/*/plugins -maxdepth 1 -name ".repin-preview-*" 2>/dev/null | sed "s#^$HOME#~#" | head -3 | tr "\n" " ")
[ -n "$rp" ] && p+=("leftover plugin update preview loaded as a plugin: $rp(move it out of the plugins folder, then restart idle)")
# secrets: .env files hold bot tokens and provider keys; an edit tool that rewrites them can reset the mode
loose=$(find "$HOME/.hermes" -maxdepth 5 -name .env -type f -perm /077 -not -path "*/hermes-agent/*" -not -path "*/node_modules/*" 2>/dev/null | sed "s#^$HOME#~#" | tr "\n" " ")
[ -n "$loose" ] && p+=("readable by other users (chmod 600 them): $loose")
# open decisions: the issue handler adds one entry per blocker and must remove it when done; stale ones hide the live asks
dec="$HOME/agents/issues/decisions.md"; [ -f "$dec" ] && { d=$(python3 - "$dec" <<'PY'
import re, sys, time
cut = time.strftime("%Y-%m-%d", time.localtime(time.time() - 14 * 86400))
# an entry's age restarts at its latest "Re-checked YYYY-MM-DD" line, so a live ask can stay without nagging
secs = re.split(r"(?m)^(?=## )", open(sys.argv[1]).read())
ages = [max(re.findall(r"(?:^## |[Rr]e-checked )(\d{4}-\d\d-\d\d)", x) or ["9999"]) for x in secs if x.startswith("## ")]
old = sorted(a for a in ages if a < cut)
print(f"{len(old)} {old[0]}" if old else "")
PY
); [ -n "$d" ] && p+=("decisions.md has ${d% *} open entries older than 14 days (oldest ${d#* }): re-check each; move done or superseded ones to ~/agents/issues/decisions-archive.md; for one still live add a line 'Re-checked YYYY-MM-DD: <why it stays>'"); }
# second brain
[ -d "$HOME/brain" ] && { git -C "$HOME/brain" rev-parse >/dev/null 2>&1 || p+=("~/brain exists but is not a git repository"); }
# document libraries for the docx/xlsx/powerpoint/pdf skills
/usr/bin/python3 "$HOME/agents/src/doclibs-check/doclibs-check" 2>/dev/null || [ ! -f "$HOME/agents/src/doclibs-check/doclibs-check" ] || p+=("document libraries missing from Hermes's venv: re-run setup/install.sh --steps third-party")
# hermes-talk: a plugin update brings a profile copy's pyproject.toml back, and the next venv sync then fails
for f in "$HOME"/.hermes/profiles/*/plugins/hermes-talk/pyproject.toml; do
  [ -e "$f" ] && p+=("hermes-talk in profile $(basename "$(dirname "$(dirname "$(dirname "$f")")")") has its pyproject.toml back (plugin update?): it collides with the default profile's package and the next venv sync fails; move it to ~/agents/src/talk-pyproject-aside/<profile>/")
done
# private terms: names a shared machine's users must not see. The list holds
# sha256 hashes of lowercase terms, so the file itself names nothing: printf %s term | sha256sum >> ~/agents/private-terms.sha256
if [ -s "$HOME/agents/private-terms.sha256" ]; then
  hits=$(/usr/bin/python3 - "$HOME/agents/private-terms.sha256" <<'PY'
import glob, hashlib, os, re, sys
bad = {l.split()[0] for l in open(sys.argv[1]) if l.strip()}
H = os.path.expanduser("~")
files = [H + "/agents/ADMIN-CHANGES.md", H + "/agents/HANDOFF.md", H + "/.hermes/SOUL.md"]
for g in ("/.hermes/profiles/*/SOUL.md", "/agents/rules/*.md", "/agents/issues/*.md", "/.hermes/memories/*.md",
          "/.hermes/profiles/*/memories/*.md", "/.hermes/skills/**/*.md", "/.hermes/plugins/ops-core/rules/*.md"):
    files += glob.glob(H + g, recursive=True)
# tool sources and commands too; small text files only
files += [f for g in ("/agents/src/**/*.py", "/agents/src/**/*.sh", "/agents/src/**/*.patch", "/.local/bin/*")
          for f in glob.glob(H + g, recursive=True) if os.path.isfile(f) and os.path.getsize(f) < 512000]
def words(t):
    for w in set(re.findall(r"[a-z0-9][a-z0-9.-]*[a-z0-9]", t)):
        s = w.split("-"); yield from ("-".join(s[i:j]) for i in range(len(s)) for j in range(i + 1, len(s) + 1))
        yield from (w.split(".", i)[-1] for i in range(1, w.count(".") + 1))  # vault.example.com -> example.com, com
out = [f.replace(H, "~") for f in files if os.path.isfile(f)
       and any(hashlib.sha256(w.encode()).hexdigest() in bad for w in words(open(f, errors="ignore").read().lower()))]
print(" ".join(out))
PY
)
  [ -n "$hits" ] && p+=("a term from ~/agents/private-terms.sha256 appears in: $hits. Reword it out: this machine's users must not see it")
fi

# orphan waits: a card parked on a role ("when Dev can provide ...") while no open card of that role names the same
# PR or issue never wakes. kanban-doctor orphan-waits is read-only; one self-check line per card and role.
kd="$HOME/agents/src/kanban-doctor/kanban-doctor"
if [ -f "$kd" ]; then
  if ow=$(/usr/bin/python3 "$kd" orphan-waits 2>&1); then
    while IFS= read -r l; do [ -n "$l" ] && p+=("orphan wait: $l"); done <<< "$ow"
  else p+=("kanban-doctor orphan-waits failed: $(tail -1 <<< "$ow" | cut -c1-200)"); fi
fi
# Hermes backups are fresh (a copy that stops is silent)
fresh() { [ -n "$1" ] && [ $(( $(date +%s) - $(stat -c %Y "$1") )) -lt 129600 ]; }
zip=$(ls -1t "$HOME"/hermes-backups/hermes-backup-*.zip 2>/dev/null | head -1)
# a new install has no backup until its first night
[ -z "$zip" ] && [ -n "$(find "$HOME/.hermes/scripts/hermes-backup.sh" -mmin -2160 2>/dev/null)" ] || fresh "$zip" \
  || p+=("no Hermes backup zip from the last 36 h in ~/hermes-backups: check the 'hermes backup' cron job")
bx=${HERMES_BACKUP_COPY_DIR:-/mnt/ext-backup}
mountpoint -q "$bx" && ! fresh "$(ls -1t "$bx"/hermes-backups/hermes-backup-*.zip 2>/dev/null | head -1)" \
  && p+=("no Hermes backup copy from the last 36 h on $bx: the backup job's drive copy is not running")
grep -qs "^[^#].*[[:space:]]${bx}[[:space:]]" /etc/fstab && ! mountpoint -q "$bx" \
  && p+=("the backup drive $bx is in /etc/fstab but not mounted: backups are not being copied to it")
# A backup much smaller than the one before usually means a step silently dropped content
bz=( $(ls -1t "$HOME"/hermes-backups/hermes-backup-*.zip 2>/dev/null | head -2) )
if [ ${#bz[@]} -eq 2 ]; then
  n0=$(stat -c %s "${bz[0]}"); n1=$(stat -c %s "${bz[1]}")
  [ "$n1" -gt 0 ] && [ $((n0 * 100 / n1)) -lt 60 ] && p+=("newest Hermes backup is under 60% of the size of the one before ($((n0/1048576)) MB vs $((n1/1048576)) MB): check what the backup job skipped")
fi
# follow-ups the agents set for themselves and never closed. A text that
# starts with a person's name ("Name: ...") is that person's to-do and is not chased here.
fu=$(python3 - <<'PY'
import datetime, json, os, re
try:
    fs = json.load(open(os.path.expanduser("~/agents/attention/followups.json")))
except (OSError, ValueError):
    fs = []
late = str(datetime.date.today() - datetime.timedelta(days=3))
print(", ".join(f["id"] for f in fs if not f.get("closed") and f.get("due", "9") < late and not re.match(r"[A-Z][a-z]+: ", f.get("text", ""))))
PY
)
[ -n "$fu" ] && p+=("follow-ups more than 3 days past due: $fu. Check each one (follow-up list), do what is left, then follow-up close ID NOTE")
# github-activity feed: its state file is replaced only after a successful poll, so an older error has cleared
gl="$HOME/.local/state/github-activity.log"; gs="$HOME/agents/github-activity/state.json"
[ -s "$gl" ] && [ -n "$(find "$gl" -mmin -1440)" ] && ! { [ -s "$gs" ] && [ "$gs" -nt "$gl" ]; } \
  && p+=("GitHub activity feed failing: see ~/.local/state/github-activity.log")
gl="$HOME/.local/state/ci-activity.log"; gs="$HOME/agents/github-activity/ci-state.json"
[ -s "$gl" ] && [ -n "$(find "$gl" -mmin -1440)" ] && ! { [ -s "$gs" ] && [ "$gs" -nt "$gl" ]; } \
  && p+=("CI activity feed failing: see ~/.local/state/ci-activity.log")
nt=$([ -s "$gs" ] && "$HOME/.local/bin/github-activity" missing 2>/dev/null | paste -sd' ')
[ -n "$nt" ] && p+=("project without activity threads: $nt. If agents develop it, run: github-activity add OWNER/REPO CHANNEL_ID PREFIX (its main channel, and how its agents' names start). If not, add it to no_threads in ~/agents/github-activity/config.json")
if [ ${#p[@]} -gt 0 ]; then
  echo "$(hostname) self-check found ${#p[@]} problem(s):"; printf -- '- %s\n' "${p[@]}"; exit 1
fi
