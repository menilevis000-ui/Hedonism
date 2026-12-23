#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("חשיפת לוגו מונפשת: כקליפ עצמאי או מעל סרטון", inp="logo", inp_help="קובץ הלוגו (PNG שקוף מומלץ)")
    ap.add_argument("--style", choices=["fade", "pop", "slide", "wipe", "shine"], default="pop",
                    help="fade: הופעה הדרגתית. pop: קפיצה. slide: החלקה מלמטה. wipe: חשיפה מצד לצד. shine: הופעה עם ברק חולף")
    ap.add_argument("--over", help="וידאו שהלוגו יופיע מעליו. ללא ערך: קליפ חדש על רקע צבעוני")
    ap.add_argument("--at", type=v.secs, default=0.3, help="זמן ההופעה בשניות")
    ap.add_argument("--duration", type=v.positive, default=3.0, help="כמה זמן הלוגו מוצג")
    ap.add_argument("--scale", type=v.unit, default=0.5, help="רוחב הלוגו ביחס לפריים 0-1")
    ap.add_argument("--bg", type=v.color, default="0B0B12", help="צבע הרקע בקליפ עצמאי")
    ap.add_argument("--size", type=v.size, default="1080x1920", help="גודל הקליפ העצמאי")
    return ap


def main(a):
    l = v.video_info(a.logo)
    s, e = a.at, a.at + a.duration
    if a.over:
        i = v.video_info(a.over)
        base, inputs, W, H, fps, tot = v.head(0, i), [a.over], i.w, i.h, i.fps, i.dur
        if s >= tot:
            v.die("--at אחרי סוף הסרטון")
        e = min(e, tot)
    else:
        (W, H), fps, tot = a.size, 30, e + .3
        base, inputs = f"color=0x{a.bg}:s={W}x{H}:r={fps}:d={tot:.3f},format=yuv420p", []
    lw = max(2, round(min(W * a.scale, H * .8 * l.w / max(1, l.h)) / 2) * 2)
    lh = max(2, round(lw * l.h / l.w / 2) * 2)
    n = len(inputs)
    inputs.append(["-loop", "1", "-framerate", f"{fps:g}", "-t", f"{e:.3f}", a.logo])
    q = f"clip((t-{s:.3f})/0.6,0,1)"
    g = f"{base}[b];[{n}:v]format=rgba,scale={lw}:{lh}:flags=lanczos"
    y = "(H-h)/2"
    if a.style == "pop":  # קפיצה עם חריגה קלה וחזרה
        k = f"max(0.02,1+2.70158*pow({q}-1,3)+1.70158*pow({q}-1,2))"
        g += f",scale=w='max(2,{lw}*{k})':h='max(2,{lh}*{k})':eval=frame:flags=bicubic"
    elif a.style == "slide":
        y = f"(H-h)/2+(H/2+h)*pow(1-{q},3)"
    elif a.style == "wipe":
        g += (f",geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*clip((clip((T-{s:.3f})/0.9,0,1)*1.1*W-X)/(W*0.1),0,1)'")
    elif a.style == "shine":
        b = f"200*exp(-pow((X+Y*0.4-(T-{s + .5:.3f})*W*1.6)/(W*0.07),2))"
        g += "," + "geq=" + ":".join(f"{c}='min(255,{c}(X,Y)+{b})'" for c in "rgb") + ":a='alpha(X,Y)'"
    if a.style != "wipe":
        g += f",fade=t=in:st={s:.3f}:d={.15 if a.style in ('pop', 'slide') else .7}:alpha=1"
    g += f",fade=t=out:st={max(s, e - .4):.3f}:d=0.4:alpha=1[l]"
    g += f";[b][l]overlay=x='(W-w)/2':y='{y}':eval=frame:eof_action=pass:enable='between(t,{s:.3f},{e:.3f})',format=yuv420p[v]"
    v.ff(a, inputs, g, src=a.over or a.logo, amap="0:a?" if a.over else None, dur=tot or None)


if __name__ == "__main__":
    main(build_parser().parse_args())
