#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("צריבת כתוביות מעוצבות ומונפשות על הסרטון")
    ap.add_argument("--subs", required=True, help="קובץ SRT, או JSON שנוצר ב-/captions-auto")
    ap.add_argument("--style", choices=["highlight", "word", "box", "classic", "bounce", "neon"], default="highlight",
                    help="highlight: המילה הנאמרת נצבעת. word: מילה בכל פעם. box: טקסט על רקע. classic: פשוט. bounce: המשפט קופץ פנימה. neon: זוהר")
    ap.add_argument("--color", type=v.color, default="FFFFFF", help="צבע הטקסט")
    ap.add_argument("--accent", type=v.color, default="FFD400", help="צבע ההדגשה, הרקע או הזוהר")
    ap.add_argument("--font-size", type=v.positive, default=6.5, help="גודל הטקסט באחוזים מהצלע הקצרה")
    ap.add_argument("--pos", choices=["bottom", "middle", "top"], default="bottom", help="מיקום")
    ap.add_argument("--margin", type=v.unit, default=0.18, help="מרחק מהקצה ביחס לגובה")
    ap.add_argument("--max-words", type=int, default=4, help="מילים מרביות על המסך")
    ap.add_argument("--font", help="קובץ גופן TTF/OTF. ברירת מחדל: Heebo Black")
    ap.add_argument("--offset", type=float, default=0.0, help="הזזת כל הכתוביות בשניות (גם שלילי)")
    return ap


def events(segs, st, col, acc, n, off, px):
    ev, C, A = [], "\\c" + v.ass_color(col) + "&", "\\c" + v.ass_color(acc) + "&"
    pad = "{\\fad(80,60)}"
    for s in segs:
        ws = [dict(q, start=q["start"] + off, end=q["end"] + off) for q in s["words"] if q["end"] + off > 0]
        for k in range(0, len(ws), 1 if st == "word" else n):
            c = ws[k:k + (1 if st == "word" else n)]
            a, b, tx = max(0, c[0]["start"]), c[-1]["end"], [v.ass_text(q["word"]) for q in c]
            if b - a < .05:
                b = a + .05
            if st == "word":
                ev.append(v.ass_event(a, b, "S", "{\\fscx70\\fscy70\\t(0,90,\\fscx108\\fscy108)\\t(90,150,\\fscx100\\fscy100)}" + tx[0]))
            elif st == "highlight":
                for j, q in enumerate(c):
                    t0, t1 = max(0, q["start"]) if j else a, c[j + 1]["start"] if j + 1 < len(c) else b
                    if t1 > t0:
                        ev.append(v.ass_event(t0, t1, "S", " ".join("{" + A + "}" + w + "{" + C + "}" if m == j else w for m, w in enumerate(tx))))
            elif st == "bounce":
                ev.append(v.ass_event(a, b, "S", "{\\fscx50\\fscy50\\t(0,120,\\fscx112\\fscy112)\\t(120,200,\\fscx100\\fscy100)\\fad(40,60)}" + " ".join(tx)))
            elif st == "neon":
                ev.append(v.ass_event(a, b, "G", "{\\blur%d}" % max(4, px // 6) + pad + " ".join(tx), 0))
                ev.append(v.ass_event(a, b, "S", pad + " ".join(tx), 1))
            else:
                ev.append(v.ass_event(a, b, "S", (pad if st == "classic" else "") + " ".join(tx)))
    return ev


def main(a):
    import subprocess
    if a.max_words < 1:
        v.die("--max-words חייב להיות 1 לפחות")
    i = v.video_info(a.input)
    fam, fd = "Heebo Black", None
    if a.font:
        r = subprocess.run(["fc-scan", "-f", "%{family[0]}", a.font], capture_output=True, text=True)
        if r.returncode or not r.stdout:
            v.die(f"לא ניתן לקרוא את הגופן {a.font}")
        fam, fd = r.stdout.strip(), Path(a.font).resolve().parent
    px = round(min(i.w, i.h) * a.font_size / 100)
    kw = dict(align={"bottom": 2, "middle": 5, "top": 8}[a.pos], mv=round(i.h * a.margin), mh=round(i.w * .07), bold=False)
    if a.style == "box":
        st = [v.ass_style("S", fam, px, a.color, outline=a.accent, back=a.accent, back_a=0, bw=px * .22, box=True, **kw)]
    elif a.style == "neon":
        st = [v.ass_style("S", fam, px, a.color, outline=a.accent, bw=px * .02, **kw), v.ass_style("G", fam, px, a.accent, outline=a.accent, bw=px * .12, **kw)]
    else:
        st = [v.ass_style("S", fam, px, a.color, bw=px * .09, sh=px * .03, **kw)]
    p = v.tmpfile(".ass")
    p.write_text(v.ass_file(i.w, i.h, st, events(v.read_subs(a.subs), a.style, a.color, a.accent, a.max_words, a.offset, px)), "utf-8")
    v.ff(a, [a.input], v.head(0, i) + "," + v.ass_filter(p, fd) + "[v]", amap="0:a?")


if __name__ == "__main__":
    main(build_parser().parse_args())
