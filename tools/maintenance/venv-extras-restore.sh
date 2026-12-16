#!/bin/bash
# Reinstall packages listed in ~/agents/src/venv-extras-baseline.txt that are gone from Hermes's venv (a venv re-sync drops our
# extras: document and chart libraries). Same versions, no deps, past uv's exclude-newer cutoff.
# Make the baseline once, after installing the extras: uv pip freeze -p <Hermes venv>/bin/python > ~/agents/src/venv-extras-baseline.txt
# (per machine; the restore does nothing without it). Called by patches/update-hermes.sh and hermes-restart-idle.
set -euo pipefail
[ -f "$HOME/agents/src/venv-extras-baseline.txt" ] || { echo "$(hostname): no venv-extras baseline, nothing to restore"; exit 0; }
HH=$HOME/.hermes; P=$HOME/agents/src/hermes-local-patches
SCRATCH=${TMPDIR:-$HH/cache/scratch}
mkdir -p "$SCRATCH"
NOW=$(mktemp "$SCRATCH/venv-now-$(date +%Y%m%d-%H%M%S)-XXXXXX.txt")
trap 'rm -f "$NOW"' EXIT
UV=$(ls -d $HH/tools/uv-*/uv 2>/dev/null | sort -V | tail -1)
V=$(python3 -c "import json,glob,os;f=max(glob.glob('$HH/installs/*/facts.json'),key=os.path.getmtime);print(json.load(open(f))['packages']['venv']['environment'])")
"$UV" pip freeze -p "$V/bin/python" > "$NOW"
miss=$(python3 - "$HOME/agents/src/venv-extras-baseline.txt" "$NOW" <<'PY'
import sys, re
def load(p): return {re.split(r"[=@ ]", l, maxsplit=1)[0].lower().replace("_", "-"): l.strip() for l in open(p) if l.strip() and not l.startswith("#")}
b, a = load(sys.argv[1]), load(sys.argv[2])
print(" ".join(v for k, v in b.items() if k not in a and "==" in v))
PY
)
if [ -n "$miss" ]; then
    "$UV" pip install -q -p "$V/bin/python" --no-deps --exclude-newer "$(date -u +%Y-%m-%dT%H:%M:%SZ)" $miss
fi
"$V/bin/python" -I -c "import docx, openpyxl, pptx, pypdf, pdfplumber, reportlab, matplotlib, plotly, pandas, seaborn"
echo "$(hostname): reinstalled $(echo $miss | wc -w) packages; document and chart libraries ok"
