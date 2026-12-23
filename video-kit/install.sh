#!/bin/bash
# מתקין את כל הפקודות אל ~/.claude/skills. בטוח להרצה חוזרת.
set -euo pipefail
src="$(cd "$(dirname "$0")" && pwd)/skills"
dst="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills"
mkdir -p "$dst"
for d in "$src"/*/; do
  n="$(basename "$d")"
  # לא דורסים Skill קיים שלא הגיע מהספרייה הזו
  if [ -e "$dst/$n" ] && [ ! -f "$dst/$n/.video-kit" ]; then
    echo "דילוג: $n כבר קיים ולא שייך לספרייה" >&2; continue
  fi
  rm -rf "${dst:?}/$n"
  cp -R "$d" "$dst/$n"
  touch "$dst/$n/.video-kit"
done
echo "הותקנו $(ls "$dst"/*/.video-kit | wc -l) פקודות ב-$dst"
if [ "${1:-}" != "--skills-only" ]; then python3 "$dst/video-setup/scripts/video_setup.py"; fi
