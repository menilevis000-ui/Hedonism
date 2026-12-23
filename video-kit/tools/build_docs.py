#!/usr/bin/env python3
"""יוצר את כל קובצי ה-SKILL.md ואת הקטלוג מתוך הסקריפטים עצמם, כך שהתיעוד תמיד תואם לקוד."""
import argparse, importlib.util, os, sys
from pathlib import Path
os.environ["VKIT_NOEXEC"] = "1"
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
SK = ROOT / "skills"
sys.path.insert(0, str(SK / "video-setup" / "lib"))

FF, PY, D3 = "ffmpeg", "ffmpeg, Python (numpy, OpenCV)", "Node.js, Playwright + Chromium, three.js, ffmpeg"
AI = "ffmpeg, Python (numpy, OpenCV, onnxruntime)"
# שם: (כלים, דוגמת שימוש, ארגומנטים מקבילים לסקריפט, הערות הפעלה)
CAT = [
 ("אפקטים קולנועיים", {
  "fx-cinematic": (FF, "clip.mp4 פסים שחורים וגרעין פילם עדין", 'clip.mp4 --bars 2.39 --grain 0.2', ""),
  "fx-glitch": (PY, "clip.mp4 גליץ' חזק בשנייה 1.5 ובשנייה 4", 'clip.mp4 --at 1.5,4 --intensity 0.8', ""),
  "fx-vhs": (PY, "clip.mp4 כמו קלטת משנת 1994", 'clip.mp4 --intensity 0.7 --stamp "PLAY 12.08.1994" --tracking', "`--stamp` תומך באנגלית ובמספרים בלבד. לכיתוב בעברית: `/text-title`."),
  "fx-shake": (FF, "clip.mp4 מכה חזקה בשנייה 2", 'clip.mp4 --mode impact --at 2 --strength 0.7', "כדאי לתאם את הזמנים עם `/sound-fx` (impact)."),
  "fx-zoom": (FF, "clip.mp4 זום איטי פנימה אל הפנים", 'clip.mp4 --mode in --amount 1.3 --focus 0.5,0.35', "כשהמשתמש מבקש להתמקד במשהו, יש להסתכל על פריים אחד מהסרטון כדי לקבוע את `--focus`."),
  "fx-speed": (FF, "clip.mp4 הילוך איטי בין שנייה 2 ל-3.5", 'clip.mp4 --ramp 2-3.5:0.3 --smooth', "קטעים שלא צוינו ב-`--ramp` נשארים במהירות רגילה. `--smooth` משפר מאוד הילוך איטי, אבל העיבוד איטי."),
  "fx-light": (PY, "clip.mp4 דליפת אור כתומה בשלוש השניות הראשונות", 'clip.mp4 --style leak --ranges 0-3', "סטרוב מוגבל ל-3 הבהובים לשנייה, מטעמי בטיחות לרגישים לאור. אין לעקוף זאת."),
  "fx-particles": (PY, "clip.mp4 קונפטי מהשנייה החמישית", 'clip.mp4 --kind confetti --ranges 5-10', ""),
  "fx-glow": (PY, "clip.mp4 קווי ניאון ורודים", 'clip.mp4 --style neon --color FF2D75', ""),
  "fx-greenscreen": (FF, "clip.mp4 להחליף את המסך הירוק ב-beach.jpg", 'clip.mp4 --bg beach.jpg', "אם נשארו שאריות ירוק, מעלים את `--similarity` בצעדים של 0.03. אם נמחקו חלקים מהדמות, מורידים. אם גוון המסך שונה, דוגמים אותו מפריים ומעבירים ב-`--key`."),
  "fx-background": (AI, "clip.mp4 לטשטש את הרקע מאחוריי", 'clip.mp4 --mode blur --blur 0.6', "מיועד לאנשים. לאובייקטים אחרים התוצאה לא מובטחת."),
 }),
 ("תלת־ממד", {
  "3d-text": (D3, "הטקסט HEDONISM בזהב, אותיות נופלות", '--text "HEDONISM" --material gold --motion letters', "ללא `--over` וללא `--bg` נוצר קובץ mov שקוף שאפשר להניח מעל כל סרטון."),
  "3d-scene": (D3, "מנהרת ניאון סגולה באורך 6 שניות", '--motion tunnel --shape ring --material neon --color 8B5CF6 --bg 05050A --duration 6', ""),
  "3d-card": (D3, "clip.mp4 על כרטיס מרחף עם רקע כהה", 'clip.mp4 --motion float --bg 101018', "`--duration` קובע את האורך, עד אורך המקור. השמע של המקור לא עובר לפלט."),
 }),
 ("לוגואים", {
  "logo-reveal": (FF, "logo.png בקפיצה, מעל clip.mp4 בשנייה 1", 'logo.png --style pop --over clip.mp4 --at 1', ""),
  "logo-watermark": (FF, "clip.mp4 עם logo.png בפינה הימנית העליונה", 'clip.mp4 --logo logo.png --pos top-right --opacity 0.8', ""),
  "logo-3d": (D3, "logo.svg מסתובב בכרום", 'logo.svg --material chrome --motion spin', "SVG נותן עובי אמיתי. PNG חייב רקע שקוף, ונשמרים בו הצבעים המקוריים. טקסט ב-SVG צריך להיות מומר לצורות (outlines)."),
 }),
 ("מעברים", {
  "transitions": (FF, "a.mp4 b.mp4 c.mp4 עם מעבר whip", 'a.mp4 b.mp4 c.mp4 --type whip --duration 0.4', "אפשר לערבב: `--type whip,flash,glitch`. המעברים whip ו-glitch איטיים יותר לעיבוד."),
 }),
 ("כיתובים וכותרות", {
  "captions-auto": ("ffmpeg, Python (sherpa-onnx, מודל Whisper שיורד בשימוש הראשון)", "talk.mp4 תמלל לעברית", 'talk.mp4 --lang he --max-words 5', "אחרי התמלול יש לקרוא את קובץ ה-SRT, לתקן טעויות ברורות, ולהציג למשתמש את הטקסט לאישור לפני צריבה עם `/captions-style`. אם מתקנים טקסט, עורכים את ה-SRT ומשתמשים בו (ולא ב-JSON). זמני המילים הם הערכה לפי אורך המילה בתוך כל משפט."),
  "captions-style": ("ffmpeg (libass)", "talk.mp4 עם talk.srt, המילה הנאמרת בצהוב", 'talk.mp4 --subs talk.srt --style highlight --accent FFD400', "אם אין קובץ כתוביות, מציעים להריץ קודם `/captions-auto`."),
  "text-title": ("ffmpeg (libass)", 'clip.mp4 כותרת "ערב טוב" במרכז', 'clip.mp4 --text "ערב טוב" --style center --at 0.5', ""),
 }),
 ("צבע", {
  "color-grade": (FF, "clip.mp4 מראה teal-orange עדין", 'clip.mp4 --look teal-orange --intensity 0.6', "אם הצילום לא מאוזן, כדאי קודם `/color-correct` ורק אחר כך עיצוב צבע."),
  "color-correct": (PY, "clip.mp4 תקן צבעים אוטומטית וחמם מעט", 'clip.mp4 --auto 0.7 --temperature 0.2', ""),
  "color-match": (PY, "clip.mp4 שייראה כמו ref.jpg", 'clip.mp4 --ref ref.jpg', ""),
 }),
 ("מוזיקה וסאונד", {
  "music-sync": (PY, "a.mp4 b.mp4 c.jpg לפי song.mp3, חצי דקה", 'a.mp4 b.mp4 c.jpg --music song.mp3 --every 2 --duration 30', "הקליפים נחתכים מתחילתם, לפי הסדר. לבחירה אוטומטית של רגעים: `/auto-montage`."),
  "music-pulse": (PY, "clip.mp4 שהתמונה תקפוץ עם הביט", 'clip.mp4 --effect zoom --strength 0.6', ""),
  "music-mix": (FF, "clip.mp4 עם song.mp3 ברקע, חלש כשמדברים", 'clip.mp4 --music song.mp3 --volume 0.3', "הווידאו עצמו לא מקודד מחדש. אין לספק מוזיקה מוגנת. משתמשים בקובץ שהמשתמש נתן."),
  "sound-fx": (PY, "clip.mp4 ווש בשנייה 1.5 ומכה בשנייה 3", 'clip.mp4 --add whoosh@1.5,impact@3', "הצלילים נוצרים בקוד ואינם מוגנים בזכויות יוצרים."),
  "audio-clean": (FF, "clip.mp4 נקה רעש והדגש דיבור", 'clip.mp4 --noise 0.5 --voice', ""),
 }),
 ("מעקב", {
  "track-object": (AI, "clip.mp4 שהכיתוב \"זה אני\" ירחף מעל הפנים", 'clip.mp4 --detect face --label "זה אני" --effect none', "לאובייקט שאינו ברשימה: מחלצים פריים, מאתרים בו את האובייקט ומעבירים `--box`. אם יש כמה מועמדים, הזיהוי האוטומטי בוחר את הגדול. לבחירת אחר משתמשים ב-`--box`."),
  "track-faces": (AI, "clip.mp4 לטשטש את כל הפנים", 'clip.mp4 --mode blur', "זיהוי אוטומטי עלול לפספס פנים בפרופיל, רחוקות או מוסתרות. בסיום חובה לומר למשתמש לצפות בתוצאה עד הסוף לפני פרסום."),
  "track-reframe": (AI, "wide.mp4 להפוך לסטורי ולעקוב אחרי הדובר", 'wide.mp4 --size 1080x1920 --follow face', ""),
  "video-stabilize": ("ffmpeg (libvidstab), Python (numpy, OpenCV)", "clip.mp4 חלק לגמרי, כמו על מסילה", 'clip.mp4 --mode smooth',
                      "`--mode smooth` מתאים כשמבקשים \"חלק לגמרי\", או כשהצילום כבר מיוצב (גימבל, DJI) ונשאר נדנוד הליכה. `--mode standard` מתאים לרעידות יד חזקות. "
                      "ב-smooth הסקריפט מדפיס את הנדנוד לפני ואחרי. אלה מדידות של אותו מנגנון שביצע את התיקון, ולכן הן אופטימיות: יש להציג אותן כהערכה. אם נבחרה החלקה קצרה, אפשר להציע להגדיל את `--max-crop`. "
                      "ייצוב לא מתקן קצב הליכה לא אחיד או מריחת תנועה."),
 }),
 ("עריכה אוטומטית", {
  "auto-montage": (PY, "כל הקליפים בתיקייה, עם song.mp3, 30 שניות, כותרת HEDONISM", '*.mp4 --music song.mp3 --duration 30 --title "HEDONISM"', "עם תיקייה: מפרטים את הקבצים בשורת הפקודה, רק את אלה שהמשתמש ביקש."),
  "auto-edit": (FF, "talk.mp4 לחתוך את כל השתיקות", 'talk.mp4 --min-silence 0.5 --punch', "אם נחתכו מילים: מורידים את `--threshold` (למשל -42) או מגדילים את `--pad`."),
  "auto-highlights": (PY, "long.mp4 לחלץ את 30 השניות הטובות", 'long.mp4 --duration 30 --clip 3', "הבחירה מבוססת על תנועה, חדות, תאורה ועוצמת קול. היא לא מבינה את התוכן."),
  "auto-scenes": (PY, "long.mp4 לפצל לפי סצנות", 'long.mp4 --sensitivity 0.5', "נוצרים קבצים ממוספרים. `--list-only` מציג רק את הזמנים."),
 }),
 ("בסיס וניהול", {
  "video-cut": (FF, "clip.mp4 להשאיר רק משנייה 5 עד 12", 'clip.mp4 --keep 5-12', ""),
  "video-export": (FF, "clip.mp4 לוואטסאפ, עד 15 מגה", 'clip.mp4 --for whatsapp --max-mb 15', "זה השלב האחרון בכל עריכה."),
  "video-setup": ("Python 3.10+, ffmpeg, Node.js", "", '', ""),
  "video-help": ("ללא", "", '', ""),
 }),
]
SPECIAL = {"video-setup": "התקנה ובדיקה של כל הכלים שספריית הווידאו צריכה", "video-help": "רשימת כל פקודות הווידאו בעברית, עם דוגמה לכל אחת"}


def load(name):
    p = SK / name / "scripts" / f"{name.replace('-', '_')}.py"
    s = importlib.util.spec_from_file_location("m_" + name.replace("-", "_"), p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def params(ap):
    rows = []
    for a in ap._actions:
        if isinstance(a, argparse._HelpAction):
            continue
        n = f"`{a.option_strings[-1]}`" if a.option_strings else f"`{a.dest}` (קובץ מקור)"
        if not a.option_strings:
            d = "חובה"
        elif a.required:
            d = "חובה"
        elif a.nargs == 0:
            d = "כבוי"
        else:
            d = "ללא" if a.default in (None, "") else f"`{a.default}`"
        ch = f" אפשרויות: {', '.join(map(str, a.choices))}." if a.choices else ""
        rows.append(f"| {n} | {(a.help or '').replace('%%', '%').rstrip('.')}.{ch} | {d} |")
    return "| פרמטר | משמעות | ברירת מחדל |\n|---|---|---|\n" + "\n".join(rows)


def skill(name, desc, tools, ex, cli, note, ap):
    fm = f'---\nname: {name}\ndescription: {desc}\ndisable-model-invocation: true\n'
    if ex:
        fm += f"argument-hint: \"{'[קובץ] [מה לעשות]' if not cli.startswith('--') else '[מה ליצור]'}\"\n"
    fm += "---\n\n"
    if name == "video-help":
        return fm + ("# /video-help\n\nהצג למשתמש את הרשימה שלמטה כפי שהיא, בעברית. אין צורך בשום כלי.\n"
                     "אם נכתב נושא או שם פקודה (\"$ARGUMENTS\"), הצג רק את השורות המתאימות. לפרמטרים המלאים של פקודה אחת אפשר לקרוא את "
                     "`${CLAUDE_SKILL_DIR}/../<שם הפקודה>/SKILL.md`.\nאל תפעיל שום פקודה אחרת ואל תיגע בקובצי וידאו.\n\n---\n\n")
    run = f'python3 "${{CLAUDE_SKILL_DIR}}/scripts/{name.replace("-", "_")}.py"'
    if name == "video-setup":
        return fm + (f"# /video-setup\n\n{desc}. אינו נוגע בסרטונים.\n\n## כלים נדרשים\n{tools}\n\n## פרמטרים\n{params(ap)}\n\n## הפעלה\n"
                     f"1. בדיקה בלבד: `{run} --check`\n2. התקנה: `{run}`\n3. הצג למשתמש את התוצאה בעברית. אם רכיב חסר, הסבר מה לא יעבוד בלעדיו.\n\n"
                     "ההתקנה נשמרת ב-`~/.cache/video-kit`. מודלי בינה מלאכותית יורדים בשימוש הראשון.\n")
    return fm + f"""# /{name}

{desc}.

בקשת המשתמש: $ARGUMENTS

## כלים נדרשים
{tools}. אם משהו חסר, הסקריפט יאמר זאת. יש להציע למשתמש את `/video-setup`.

## פרמטרים
{params(ap)}

## הוראות הפעלה
1. תרגם את בקשת המשתמש לפרמטרים שבטבלה. מה שלא צוין נשאר בברירת המחדל.
2. עבוד רק על הקבצים שהמשתמש ציין בבקשה הזו. אם לא צוין קובץ נדרש, שאל. אל תחפש ואל תבחר סרטונים בעצמך.
3. הרץ:
   ```bash
   {run} {cli}
   ```
4. בסרטון ארוך, או כשהמשתמש מתלבט, הרץ קודם עם `--preview` (אם קיים בטבלה) לשם קובץ נפרד.
5. מסור למשתמש את קובץ הפלט וסכם בעברית מה נעשה ואילו ערכים אפשר לשנות.
{f'''
## הערות
{note}
''' if note else ''}
## כללים
- קובץ המקור לעולם לא נדרס. השתמש ב-`--overwrite` רק אם המשתמש ביקש להחליף פלט קיים.
- אל תוסיף אפקטים שלא התבקשו ואל תפעיל פקודות נוספות על דעת עצמך.
- אם הסקריפט נכשל, הצג את השגיאה כפי שהיא ואל תדווח על הצלחה.

## דוגמה
`/{name} {ex}`
"""


def main():
    md = ["# פקודות הווידאו", ""]
    n = 0
    for cat, items in CAT:
        md += [f"## {cat}", "", "| פקודה | מה היא עושה | דוגמה |", "|---|---|---|"]
        for name, (tools, ex, cli, note) in items.items():
            ap = None if name == "video-help" else load(name).build_parser()
            desc = SPECIAL.get(name) or ap.description
            desc = desc.replace(": ", " – ")  # נקודתיים שוברות YAML
            (SK / name / "SKILL.md").write_text(skill(name, desc, tools, ex, cli, note, ap), "utf-8")
            md.append(f"| `/{name}` | {desc} | `/{name}{' ' + ex if ex else ''}` |")
            n += 1
        md.append("")
    md += ["אפשר לכתוב את הבקשה במילים חופשיות אחרי שם הפקודה. בכל פקודה שיוצרת וידאו אפשר לבקש \"תצוגה מקדימה\".", ""]
    with open(SK / "video-help" / "SKILL.md", "a", encoding="utf-8") as f:
        f.write("\n".join(md))
    (ROOT / "COMMANDS.md").write_text("\n".join(md), "utf-8")
    on_disk = {p.name for p in SK.iterdir() if p.is_dir()}
    listed = {k for _, i in CAT for k in i}
    if on_disk != listed:
        sys.exit(f"אי התאמה בין התיקיות לקטלוג: {on_disk ^ listed}")
    print(f"נוצרו {n} פקודות")


if __name__ == "__main__":
    main()
