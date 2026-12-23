---
name: video-setup
description: התקנה ובדיקה של כל הכלים שספריית הווידאו צריכה
disable-model-invocation: true
---

# /video-setup

התקנה ובדיקה של כל הכלים שספריית הווידאו צריכה. אינו נוגע בסרטונים.

## כלים נדרשים
Python 3.10+, ffmpeg, Node.js

## פרמטרים
| פרמטר | משמעות | ברירת מחדל |
|---|---|---|
| `--check` | בדיקה בלבד, בלי להתקין. | כבוי |
| `--models` | הורדה מראש של מודלי הבינה המלאכותית הקטנים (אחרת הם יורדים בשימוש הראשון). | כבוי |
| `--whisper` | הורדה מראש של מודל תמלול. אפשרויות: tiny, base, small, medium, turbo. | ללא |

## הפעלה
1. בדיקה בלבד: `python3 "${CLAUDE_SKILL_DIR}/scripts/video_setup.py" --check`
2. התקנה: `python3 "${CLAUDE_SKILL_DIR}/scripts/video_setup.py"`
3. הצג למשתמש את התוצאה בעברית. אם רכיב חסר, הסבר מה לא יעבוד בלעדיו.

ההתקנה נשמרת ב-`~/.cache/video-kit`. מודלי בינה מלאכותית יורדים בשימוש הראשון.
