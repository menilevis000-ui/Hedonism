# video-kit – ספריית פקודות לעריכת וידאו

41 פקודות ל-Claude Code. הרשימה המלאה: [COMMANDS.md](COMMANDS.md), או `/video-help` בשיחה.

## התקנה
```bash
./video-kit/install.sh                 # מעתיק ל-~/.claude/skills ומתקין את הכלים
./video-kit/install.sh --skills-only   # רק הפקודות
```
נדרשים Python 3.10+, ffmpeg (עם libass ו-vidstab) ו-Node.js עם Playwright. לבדיקה: `/video-setup`.

## מבנה
- `skills/<פקודה>/SKILL.md` – הגדרת הפקודה. נוצר אוטומטית, לא לערוך ידנית.
- `skills/<פקודה>/scripts/` – הסקריפט.
- `skills/video-setup/lib/` – קוד משותף, מנוע התלת־ממד וגופני Heebo (רישיון OFL).
- `tools/build_docs.py` – יוצר את התיעוד מתוך הפרמטרים שבקוד. להריץ אחרי כל שינוי בסקריפט.
- `tests/` – בדיקות שאינן קוראות או יוצרות וידאו. להריץ עם `~/.cache/video-kit/venv/bin/python`.

הפקודות מסומנות `disable-model-invocation`: Claude לא מפעיל אותן מיוזמתו, רק כשמקלידים אותן.
