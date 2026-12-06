#!/bin/bash
# Installs the model-panel skill, the oc dispatcher and the four opencode agents.
# Existing files are moved to ~/.model-panel-backup/<date>/ before being replaced.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
STAMP="$(date +%Y%m%d-%H%M%S)"
SKILL="$HOME/.claude/skills/model-panel"
AGENTS="${OPENCODE_CONFIG_DIR:-$HOME/.config/opencode}/agent"
BIN="$HOME/.local/bin"

BACKUP="$HOME/.model-panel-backup/$STAMP"
# Moved out of the skills and agent folders, so no old copy loads twice.
backup() {
  if [ -e "$1" ] || [ -L "$1" ]; then
    mkdir -p "$BACKUP"; mv "$1" "$BACKUP/"; echo "moved old $(basename "$1") to $BACKUP/"
  fi
}

mkdir -p "$(dirname "$SKILL")" "$AGENTS" "$BIN"
backup "$SKILL"; cp -R "$HERE/skills/model-panel" "$SKILL"; chmod +x "$SKILL/scripts/oc"
for f in "$HERE"/agents/*.md; do backup "$AGENTS/$(basename "$f")"; cp "$f" "$AGENTS/"; done
backup "$BIN/oc"; ln -s "$SKILL/scripts/oc" "$BIN/oc"
echo "Installed. Check: oc ask reviewer -t 120 -- \"Reply with the single word OK.\""
