#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("כותרות מונפשות: כותרת מרכזית, פס שם תחתון, הקלדה")
    ap.add_argument("--text", required=True, help="הכותרת")
    ap.add_argument("--subtitle", default="", help="שורה משנית")
    ap.add_argument("--style", choices=["center", "lower", "type", "slide", "blur"], default="center",
                    help="center: קפיצה במרכז. lower: פס שם תחתון. type: אות אחר אות. slide: כניסה מהצד. blur: מטשטוש לחדות")
    ap.add_argument("--at", type=v.secs, default=0.5, help="זמן ההופעה")
    ap.add_argument("--duration", type=v.positive, default=3.0, help="משך ההצגה")
    ap.add_argument("--color", type=v.color, default="FFFFFF", help="צבע הטקסט")
    ap.add_argument("--accent", type=v.color, default="FF2D75", help="צבע השורה המשנית והפס")
    ap.add_argument("--font-size", type=v.positive, default=10, help="גודל באחוזים מהצלע הקצרה")
    return ap


def main(a):
    i = v.video_info(a.input)
    W, H, s, e = i.w, i.h, a.at, a.at + a.duration
    if i.dur and s >= i.dur:
        v.die("--at אחרי סוף הסרטון")
    tx, sub = v.ass_text(a.text), v.ass_text(a.subtitle)
    rtl = any("\u0590" <= c <= "\u05ff" for c in a.text)
    px = round(min(W, H) * a.font_size / 100 * (.6 if a.style == "lower" else 1))
    S = [v.ass_style("T", "Heebo Black", px, a.color, bw=px * .04, sh=px * .04, align=5, bold=False),
         v.ass_style("U", "Heebo", round(px * .5), a.accent, bw=px * .03, align=5)]
    ev, out = [], "\\fad(0,250)"
    x, y = W // 2, H // 2
    if a.style == "lower":
        an, edge, y = (6 if rtl else 4), round(W * (.93 if rtl else .07)), round(H * .8)
        d = -1 if rtl else 1
        off = edge - d * round(W * .6)
        bar = f"m 0 0 l {round(px * .14)} 0 {round(px * .14)} {round(px * 1.9)} 0 {round(px * 1.9)}"
        ev.append(v.ass_event(s, e, "T", "{\\an5\\pos(%d,%d)\\bord0\\shad0\\c%s&\\fscy0\\t(0,250,\\fscy100)%s\\p1}%s" % (edge, y + px * .35, v.ass_color(a.accent), out, bar)))
        x = edge + d * round(px * .4)
        for st, t, dy, dl in (("T", tx, 0, .15), ("U", sub, px * .9, .25)):
            if t:
                ev.append(v.ass_event(s + dl, e, st, "{\\an%d\\move(%d,%d,%d,%d,0,350)\\fad(200,250)}%s" % (an, off, y + dy, x, y + dy, t)))
    else:
        fx = {"center": "\\pos(%d,%d)\\fscx40\\fscy40\\t(0,180,\\fscx110\\fscy110)\\t(180,280,\\fscx100\\fscy100)" % (x, y),
              "slide": "\\move(%d,%d,%d,%d,0,350)" % (W * 1.6 if rtl else -W * .6, y, x, y),
              "blur": "\\pos(%d,%d)\\blur30\\alpha&HFF&\\t(0,600,\\blur0\\alpha&H00&)" % (x, y), "type": ""}[a.style]
        if a.style == "type":
            # אותיות עתידיות שקופות, כך שהשורה לא זזה בזמן ההקלדה
            n, dt = len(a.text), min(.07, a.duration * .5 / max(1, len(a.text)))
            for k in range(1, n + 1):
                t1 = s + k * dt if k < n else e
                ev.append(v.ass_event(s + (k - 1) * dt, t1, "T", "{\\pos(%d,%d)%s}%s{\\alpha&HFF&}%s" % (x, y, out if k == n else "", v.ass_text(a.text[:k]), v.ass_text(a.text[k:]))))
        else:
            ev.append(v.ass_event(s, e, "T", "{" + fx + out + "}" + tx))
        if sub:
            ev.append(v.ass_event(s + .35, e, "U", "{\\pos(%d,%d)\\fad(300,250)}%s" % (x, y + px * 1.0, sub)))
    p = v.tmpfile(".ass")
    p.write_text(v.ass_file(W, H, S, ev), "utf-8")
    v.ff(a, [a.input], v.head(0, i) + "," + v.ass_filter(p) + "[v]", amap="0:a?")


if __name__ == "__main__":
    main(build_parser().parse_args())
