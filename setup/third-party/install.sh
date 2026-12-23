#!/bin/bash
# Third-party pieces this setup uses, at the versions it was tested with. Nothing here is copied into the kit;
# each comes from its own source. Re-running is safe. Review each project before installing it on your machine.
set -uo pipefail
HH="$HOME/.hermes"; SK="$HOME/agents/shared-skills"; mkdir -p "$SK"
HERMES="$HOME/.local/bin/hermes"
VENV_PY=$(python3 -c "import json,glob,os;f=sorted(glob.glob(os.path.expanduser('~/.hermes/installs/*/facts.json')),key=os.path.getmtime)[-1];print(json.load(open(f))['packages']['venv']['environment']+'/bin/python')")
UV=$(ls -d "$HH"/tools/uv-*/uv 2>/dev/null | tail -1)
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
pin() { git clone -q "$1" "$T/$2" && git -C "$T/$2" -c advice.detachedHead=false checkout -q "$3"; }

echo "== Hermes plugins (official and community catalog, pinned)"
"$HERMES" plugins install claude-subscription-directsdk --ref 83f0a896b3518c7131181838e340c9a80c79524d --yes-deps --no-enable || echo "  install claude-subscription-directsdk by hand: hermes plugins install --help"
"$HERMES" plugins install holographic --ref 6fe7d424cdc1b197e4a1f2dc1542e9e3869bf4f0 --yes-deps --no-enable || echo "  install holographic by hand (repo itpartypattaya/hermes-plugin-holographic @ 6fe7d42)"

echo "== Shared skills (pinned upstream commits)"
pin https://github.com/ayghri/i-have-adhd adhd 1ecea19 && rm -rf "$SK/i-have-adhd" && cp -r "$T/adhd/skills/i-have-adhd" "$SK/" && cp "$T/adhd/LICENSE" "$SK/i-have-adhd/"
pin https://github.com/anthropics/knowledge-work-plugins kwp 2574e29 && rm -rf "$SK/data-visualization" && cp -r "$T/kwp/data/skills/data-visualization" "$SK/" && cp "$T/kwp/LICENSE" "$SK/data-visualization/"
pin https://github.com/cloudflare/security-audit-skill sas c1c8a8c && rm -rf "$SK/security-audit" && cp -r "$T/sas/skills/security-audit" "$SK/" && cp "$T/sas/LICENSE" "$SK/security-audit/"
# Anthropic's frontend-design: from the Claude Code plugin cache when Claude Code has it installed
FD=$(ls -d "$HOME"/.claude/plugins/cache/claude-plugins-official/frontend-design/*/skills/frontend-design 2>/dev/null | tail -1)
[ -n "$FD" ] && { rm -rf "$SK/frontend-design"; cp -r "$FD" "$SK/"; } || echo "  frontend-design: install Claude Code's frontend-design plugin first (setup/devtools), then re-run"

echo "== obra/superpowers Hermes plugin (pinned) without its session-start injection"
for d in "$HH" "$HH"/profiles/*; do [ -f "$d/config.yaml" ] || continue
  [ -d "$d/plugins/superpowers" ] || git clone -q https://github.com/obra/superpowers.git "$d/plugins/superpowers"
  git -C "$d/plugins/superpowers" -c advice.detachedHead=false checkout -q 2ce8aa15
done
echo "  then: python $HOME/agents/src/speed-tune/tune.py --dry-run (and without --dry-run) to drop its injection and prune unused skills"

echo "== watermarks-remover 0.7.0 (command-line cleaners only, for the remove-ai-marks skill)"
W="$HOME/agents/watermarks-remover"
pin https://github.com/guillaumemeyer/watermarks-remover wm 321d93d2efd6a8b26915c5eb5193d9d1701e2c4b && rm -rf "$W" && mkdir -p "$W" && cp "$T/wm/LICENSE" "$W/" \
  && cp "$T"/wm/service/scripts/{clean_file,inspect_file,av_meta,common,container_meta,format_dispatch,image_meta,text_unicode}.py "$W/" \
  && sed -i 's/+ "\.qpdf-tmp"/+ ".qpdf-tmp.pdf"/' "$W/container_meta.py" && grep -q "qpdf-tmp.pdf" "$W/container_meta.py" && echo "  ok" || echo "  failed"   # Ubuntu's AppArmor profile lets qpdf write only *.pdf
command -v exiftool >/dev/null && command -v qpdf >/dev/null || echo "  PDFs also need: sudo apt-get install --no-install-recommends libimage-exiftool-perl qpdf"

echo "== Voice: Hermes's local speech-to-text (faster-whisper) and Edge text-to-speech extras"
# Without them Discord voice joins but never answers: speech arrives, transcription fails and is dropped silently.
# Recorded in Hermes's install facts, so later venv syncs keep them. Runs before the document libraries (it re-syncs the venv).
"$HERMES" pm install --extra edge-tts --extra stt-whisper </dev/null >/dev/null 2>&1 && echo "  ok" || echo "  failed: run hermes pm install --extra edge-tts --extra stt-whisper"
ldconfig -p | grep -q libopus || echo "  Discord voice playback also needs the Opus codec: sudo apt-get install libopus0"

echo "== Document libraries for Hermes's built-in docx/xlsx/powerpoint/pdf skills"
[ -n "$UV" ] && "$UV" pip install -q -p "$VENV_PY" python-docx openpyxl python-pptx pypdf reportlab pdfplumber pypdfium2 && echo "  ok"

echo "== camofox-browser 1.18.1 (browser backend; run it with setup/services/run/camofox.run)"
NODE=$(ls -d "$HH"/tools/node-*/bin 2>/dev/null | tail -1)
mkdir -p "$HOME/camofox" && cd "$HOME/camofox" && [ -f package.json ] || printf '{"dependencies":{"@askjo/camofox-browser":"1.18.1"},"overrides":{"playwright-core":"1.63.0"}}\n' > package.json
PATH="$NODE:$PATH" npm install --no-audit --no-fund >/dev/null 2>&1 && echo "  ok" || echo "  npm install failed in ~/camofox"

echo "== hermes-talk 0.22.1 (realtime voice on the ChatGPT subscription), memory-wiki (dashboard tab) and camofox (browser tools), every profile"
# Talk ships a pyproject.toml named "hermes-talk"; all profiles share one venv workspace, so a second profile's copy
# collides ("Two workspace members are both named hermes-talk"). Profile copies don't need it (its deps are core).
for d in "$HH" "$HH"/profiles/*; do [ -f "$d/config.yaml" ] || continue; n=$(basename "$d"); P=(); [ "$d" = "$HH" ] || P=(-p "$n")
  [ -d "$d/plugins/hermes-talk" ] || "$HERMES" "${P[@]}" plugins install hermes-talk --no-deps </dev/null >/dev/null 2>&1
  [ -d "$d/plugins/memory-wiki" ] || "$HERMES" "${P[@]}" plugins install hermes-memory-wiki --no-deps </dev/null >/dev/null 2>&1
  # browser tools for Camofox (left core in 0.23.0); Hermes adds it only to homes migrated from older versions
  [ -d "$d/plugins/camofox" ] || "$HERMES" "${P[@]}" plugins install camofox --ref 1138f25c8b7b5a8fb882b3161e248f29abbd1a46 --no-enable </dev/null >/dev/null 2>&1
  if [ "$d" != "$HH" ] && [ -f "$d/plugins/hermes-talk/pyproject.toml" ]; then
    mkdir -p "$HOME/agents/src/talk-pyproject-aside/$n" && mv "$d/plugins/hermes-talk/pyproject.toml" "$HOME/agents/src/talk-pyproject-aside/$n/"; fi
  for pl in hermes-talk memory-wiki; do "$HERMES" "${P[@]}" plugins enable "$pl" --no-allow-tool-override </dev/null >/dev/null 2>&1 || echo "  enable $pl in $n failed"; done
  grep -q '^TALK_PROVIDER=' "$d/.env" 2>/dev/null || printf '
# hermes-talk: OpenAI Realtime on the ChatGPT subscription only, never a metered key
TALK_PROVIDER=openai
TALK_PREFER_CODEX_OAUTH=true
' >> "$d/.env"
done
echo "  Discord voice: put TALK_DISCORD_OPERATOR_USER_IDS=<discord ids> in each profile's .env (who may run mutating tools by voice)"

echo "== Agent Reach 1.6.1 (read-only GitHub, YouTube, web, ... for agents); skill linked into Claude Code and every profile"
# uv-managed Python: a system python without ensurepip can't build Agent Reach's private yt-dlp/ffmpeg venvs.
# AGENT_REACH_LANG=en, or its skill is written in Chinese unless the locale starts with en.
AW=agent_reach-1.6.1-py3-none-any.whl
curl -fsSL -o "$T/$AW" "https://github.com/Panniantong/Agent-Reach/releases/download/v1.6.1/$AW"   && echo "6a1085cae53118c5f1271ab24041e55ec17c509932612b919208f04d10183acb  $T/$AW" | sha256sum -c - >/dev/null   && "$UV" tool install -q --force --managed-python --python 3.13 "$T/$AW"   && mkdir -p "$HOME/.agent-reach" && (cd "$HOME" && AGENT_REACH_LANG=en "$HOME/.local/bin/agent-reach" setup </dev/null > "$HOME/.agent-reach/setup.json" 2>&1)   && for s in "$HH"/profiles/*/skills; do [ -e "$s/agent-reach" ] || ln -s "$HOME/.agents/skills/agent-reach" "$s/agent-reach"; done   && echo "  ok" || echo "  agent-reach install failed"
grep -q AGENT_REACH_LANG "$HOME/.profile" 2>/dev/null || echo 'export AGENT_REACH_LANG=en' >> "$HOME/.profile"

echo "== markitdown 0.1.9 (document to Markdown, for the markitdown skill)"
[ -n "$UV" ] && "$UV" tool install -q "markitdown[all]==0.1.9" && echo "  ok"

echo "== Role skills from the hub: ast-grep + Android agp-9-upgrade (*-dev), playwright-cli (*-qa, *-design), Trail of Bits differential-review (*-architect, *-qa)"
# Hub installs follow upstream; tested at microsoft/playwright-cli 4bc00fb, android/skills bf68e2d, trailofbits/skills e4dd0bb.
# Binaries go to user prefixes (no sudo). ast-grep gets its own prefix so only `ast-grep` reaches PATH: `sg` is util-linux's setgroups.
PATH="$NODE:$PATH" npm i -g --prefix "$HOME/.local/share/ast-grep" @ast-grep/cli@0.51.1 --no-audit --no-fund >/dev/null 2>&1 \
  && ln -sf "$HOME/.local/share/ast-grep/bin/ast-grep" "$HOME/.local/bin/ast-grep" && echo "  ast-grep ok" || echo "  npm install @ast-grep/cli failed"
PATH="$NODE:$PATH" npm i -g --prefix "$HOME/.local" @playwright/cli@0.1.23 --no-audit --no-fund >/dev/null 2>&1 && echo "  playwright-cli ok" || echo "  npm install @playwright/cli failed"
CHROMIUM=$(ls -d "$HH"/tools/chromium-*/chrome-linux64/chrome 2>/dev/null | tail -1)
hub() { [ -n "$(find "$2/skills" -maxdepth 2 -type d -name "${1##*/}" 2>/dev/null)" ] || "$HERMES" -p "$(basename "$2")" skills install "$1" --yes </dev/null >/dev/null 2>&1 || echo "  $1 into $(basename "$2") failed"; }
for d in "$HH"/profiles/*; do [ -f "$d/config.yaml" ] || continue
  case "$d" in *-dev) hub official/software-development/ast-grep "$d"; hub skills-sh/android/skills/build-system/agp/agp-9-upgrade "$d" ;; esac
  case "$d" in *-architect|*-qa) hub skills-sh/trailofbits/skills/plugins/differential-review/skills/differential-review "$d" ;; esac
  case "$d" in *-qa|*-design) hub skills-sh/microsoft/playwright-cli/skills/playwright-cli "$d"
    # playwright-cli defaults to Google Chrome; point it at Hermes's Chromium instead of downloading a browser
    [ -n "$CHROMIUM" ] && ! grep -q '^PLAYWRIGHT_MCP_EXECUTABLE_PATH=' "$d/.env" 2>/dev/null && printf '\nPLAYWRIGHT_MCP_EXECUTABLE_PATH=%s\n' "$CHROMIUM" >> "$d/.env" ;; esac
done
echo "== gitleaks 8.30.1 (secret scan before devops pushes; rule 66-secret-scan)"
T=$(mktemp -d) && GL=https://github.com/gitleaks/gitleaks/releases/download/v8.30.1 \
  && curl -fsSL -o "$T/g.tgz" "$GL/gitleaks_8.30.1_linux_x64.tar.gz" && curl -fsSL -o "$T/sums" "$GL/gitleaks_8.30.1_checksums.txt" \
  && (cd "$T" && grep " gitleaks_8.30.1_linux_x64.tar.gz$" sums | sed "s/gitleaks_8.30.1_linux_x64.tar.gz/g.tgz/" | sha256sum -c - >/dev/null) \
  && tar xzf "$T/g.tgz" -C "$T" gitleaks && install -m 755 "$T/gitleaks" "$HOME/.local/bin/gitleaks" && echo "  ok" || echo "  gitleaks install failed"; rm -rf "$T"
# Coding-relevant skills for the coding CLIs (Claude Code, Codex): team skills, review/search tools, Flutter and Dart
bash "$(dirname "$0")/cli-skills.sh"

echo "== Web UIs: Hermes's own Webapp (9120, served by the gateway); set its sign-in with tools/ui-password/ui-password"
echo "== Optional hub skills (per profile): hermes -p <profile> skills install skills-sh/supabase/agent-skills/skills/supabase"
echo "   and the Flutter/Dart set: skills-sh/flutter/agent-plugins/skills/<skill>"
