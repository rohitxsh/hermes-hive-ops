#!/bin/bash
# Daily Hermes backup (Hermes cron "hermes backup", 02:30, no LLM): every profile's config, skills,
# sessions, memory, cron jobs, .env and logins, zipped to ~/hermes-backups (keeps 7; 2 once a backup-drive copy exists) plus a copy on the
# backup drive (below). It runs before a nightly VM or disk backup, so that image holds it too.
# Restore: `hermes import <zip>`.
# Archives contain logins; protect partial and failed writes, not just success.
umask 077
# Silent when it works; on failure prints the error (posted by Hermes as a failure notice).
export PATH="$HOME/.local/bin:$PATH"
dir="$HOME/hermes-backups"; mkdir -p "$dir"; chmod 700 "$dir"
zip="$dir/hermes-backup-$(date +%F).zip"
if ! out=$(hermes backup -o "$zip" -k 7 2>&1); then
  # A file a running agent deleted mid-backup (temp process output) leaves a good archive: Hermes says "Archive kept"
  # and every skipped file is Errno 2. Anything else is a real failure.
  if ! { [ -s "$zip" ] && printf '%s' "$out" | grep -q 'Archive kept' \
         && ! printf '%s' "$out" | grep '\[Errno' | grep -qv 'Errno 2\]'; }; then
    echo "Hermes backup failed: $(printf '%s' "$out" | grep -v 'Command helper' | tail -3)"; exit 1
  fi
fi
# Kanban scratch workspaces (test builds, per-round evidence copies) can reach tens of GB; the nightly VM image keeps
# them, so the zip leaves them out. zip exits 12 when nothing matched.
zip -q -d "$zip" 'kanban/workspaces/*' >/dev/null 2>&1 || true
chmod 600 "$dir"/hermes-backup-*.zip  # the zip holds .env files and logins
[ -s "$zip" ] || { echo "Hermes backup produced no file at $zip"; exit 1; }
# Extras outside Hermes (17 Dec: a self-hosted password vault's database had no backup): ~/agents/backup-extras.txt
# lists one absolute path per line (# comments). SQLite databases (*.db, *.sqlite3) are copied with sqlite3's online
# .backup (sudo -n when root owns them, as a container's data often is), other files and folders as they are; all go
# into one private tar next to the zip, with the same retention and backup-drive copy.
extras="$HOME/agents/backup-extras.txt"
if [ -s "$extras" ]; then
  stage=$(mktemp -d); tarf="$dir/extras-$(date +%F).tar.gz"; bad=""
  while IFS= read -r src || [ -n "$src" ]; do
    case "$src" in ''|'#'*) continue ;; esac
    dst="$stage${src}"; mkdir -p "$(dirname "$dst")"
    case "$src" in
      *.db|*.sqlite3)
        # sqlite3 creates a missing source as an empty database and calls that a success
        [ -s "$src" ] || sudo -n test -s "$src" 2>/dev/null || { bad="$bad $src"; continue; }
        sqlite3 "$src" ".backup '$dst'" 2>/dev/null || sudo -n sqlite3 "$src" ".backup '$dst'" 2>/dev/null \
          || { bad="$bad $src"; continue; }
        [ -O "$dst" ] || sudo -n chown "$(id -u):$(id -g)" "$dst" ;;
      *) cp -a "$src" "$dst" 2>/dev/null || sudo -n cp -a "$src" "$dst" 2>/dev/null || { bad="$bad $src"; continue; }
         sudo -n chown -R "$(id -u):$(id -g)" "$dst" 2>/dev/null || true ;;
    esac
  done < "$extras"
  if tar -C "$stage" -czf "$tarf.tmp" . && chmod 600 "$tarf.tmp" && mv "$tarf.tmp" "$tarf"; then rm -rf "$stage"
  else rm -rf "$stage" "$tarf.tmp"; echo "Hermes backup: writing the extras archive failed"; exit 1; fi
  [ -z "$bad" ] || echo "Hermes backup: could not copy extras:$bad"
  ls -1t "$dir"/extras-*.tar.gz 2>/dev/null | tail -n +8 | xargs -r rm -f --
fi
# Second copy on the backup drive (a separate disk, e.g. the host's USB HDD) when one is mounted, so a restore
# doesn't need the VM image. Same 7-day retention. Set HERMES_BACKUP_COPY_DIR to use another mount.
ext=${HERMES_BACKUP_COPY_DIR:-/mnt/ext-backup}
if mountpoint -q "$ext" && [ -w "$ext" ]; then
  mkdir -p "$ext/hermes-backups" && chmod 700 "$ext/hermes-backups" && cp "$zip" "$ext/hermes-backups/" \
    && chmod 600 "$ext/hermes-backups/${zip##*/}" || { echo "Hermes backup: copy to $ext failed"; exit 1; }
  ls -1t "$ext"/hermes-backups/hermes-backup-*.zip | tail -n +8 | xargs -r rm -f --
  if [ -s "${tarf:-}" ]; then
    cp "$tarf" "$ext/hermes-backups/" && chmod 600 "$ext/hermes-backups/${tarf##*/}" || echo "Hermes backup: extras copy to $ext failed"
    ls -1t "$ext"/hermes-backups/extras-*.tar.gz 2>/dev/null | tail -n +8 | xargs -r rm -f --
    ls -1t "$dir"/extras-*.tar.gz | tail -n +3 | xargs -r rm -f --
  fi
  # the 7-day history now lives on the backup drive; keep only the newest 2 on the VM disk, so the nightly VM image
  # (which already includes this disk) doesn't carry seven more copies of the same data
  ls -1t "$dir"/hermes-backup-*.zip | tail -n +3 | xargs -r rm -f --
fi
