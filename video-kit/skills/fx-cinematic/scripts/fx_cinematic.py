#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("מראה קולנועי: פסים, גרעין פילם, וינייטה וזוהר רך")
    ap.add_argument("--bars", type=float, default=2.39, help="יחס הפסים השחורים (2.39, 2.0, 1.85). 0 מבטל")
    ap.add_argument("--grain", type=v.unit, default=0.25, help="עוצמת גרעין הפילם 0-1")
    ap.add_argument("--vignette", type=v.unit, default=0.4, help="החשכת קצוות 0-1")
    ap.add_argument("--bloom", type=v.unit, default=0.25, help="זוהר באזורים הבהירים 0-1")
    ap.add_argument("--fps24", action="store_true", help="המרה ל-24 פריימים לשנייה")
    return ap


def main(a):
    i = v.video_info(a.input)
    g = v.head(0, i, 24 if a.fps24 else None, "gbrp")
    if a.bloom:
        s = max(4, i.h / 60)
        g += (f",split[b0][b1];[b1]curves=all='0/0 0.55/0 1/1',gblur=sigma={s:.1f}:steps=2[b2];"
              f"[b0][b2]blend=all_mode=screen:all_opacity={a.bloom}")
    g += ",format=yuv420p"
    if a.vignette:
        g += f",vignette=angle={a.vignette * 0.9:.3f}"
    if a.grain:
        g += f",noise=c0s={max(1, round(a.grain * 30))}:c0f=t+u"
    # פסים לרוחב בסרטון רחב, ובסרטון אנכי רק אם היחס המבוקש מתאים
    if a.bars and i.w / i.h < a.bars:
        if i.w >= i.h:
            b = round((i.h - i.w / a.bars) / 4) * 2
        else:
            b = round(i.h * 0.08 / 2) * 2  # בסרטון אנכי: פסים סמליים כדי לא לאבד את התמונה
        g += f",drawbox=0:0:iw:{b}:black:fill,drawbox=0:ih-{b}:iw:{b}:black:fill"
    v.ff(a, [a.input], g + "[v]", amap="0:a?")


if __name__ == "__main__":
    main(build_parser().parse_args())
