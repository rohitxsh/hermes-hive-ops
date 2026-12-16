#!/bin/bash
# sudo setup/services/install-services.sh <user> [service...]   (default: hermes; docling needs `install-devtools.sh docling` first)
# Installs the agent-worker@ template, copies the chosen run scripts to ~<user>/agents/<service>/run, writes a
# credentials drop-in naming the sealed credentials each one reads, and enables the services. Seal the credentials
# first (README: "Secrets"), or the service won't start.
set -euo pipefail
U=$1; shift; SVCS=${*:-hermes}; HOMEDIR=$(getent passwd "$U" | cut -d: -f6); HERE=$(cd "$(dirname "$0")" && pwd)
sed "s#__USER__#$U#; s#__HOME__#$HOMEDIR#g" "$HERE/agent-worker@.service.template" > /etc/systemd/system/agent-worker@.service
declare -A CREDS=([hermes]="discord_bot_token" [camofox]="ui_password" [vaultwarden]="" [docling]="")
for s in $SVCS; do
  install -d -o "$U" -g "$U" "$HOMEDIR/agents/$s"
  install -m 755 -o "$U" -g "$U" "$HERE/run/$s.run" "$HOMEDIR/agents/$s/run"
  if [ -n "${CREDS[$s]:-}" ]; then
    install -d "/etc/systemd/system/agent-worker@$s.service.d"
    { echo "[Service]"; for c in ${CREDS[$s]}; do echo "LoadCredentialEncrypted=$c"; done; } > "/etc/systemd/system/agent-worker@$s.service.d/credentials.conf"
  fi
  if [ "$s" = docling ]; then  # bounded so a large document can't starve the agents (17 Dec 2026)
    install -d "/etc/systemd/system/agent-worker@$s.service.d"
    printf '[Service]\nMemoryMax=4G\nNice=10\n' > "/etc/systemd/system/agent-worker@$s.service.d/limits.conf"
  fi
done
systemctl daemon-reload
# unattended upgrades run needrestart, which would restart Hermes under running agents: route it through the idle helper
if [ -d /etc/needrestart/restart.d ]; then
  sed "s#__HOME__#$HOMEDIR#g" "$HERE/needrestart-hermes.hook" > /etc/needrestart/restart.d/agent-worker@hermes.service
  chmod 755 /etc/needrestart/restart.d/agent-worker@hermes.service
fi
# a VM has no firmware for fwupd; its hourly refresh hung in the kernel, piled up unkillable processes and wedged systemd
if systemd-detect-virt --vm --quiet 2>/dev/null; then
  systemctl mask fwupd.service fwupd-refresh.service fwupd-refresh.timer >/dev/null 2>&1 || true
fi
for s in $SVCS; do systemctl enable --now "agent-worker@$s" && echo "agent-worker@$s: $(systemctl is-active agent-worker@$s)"; done
