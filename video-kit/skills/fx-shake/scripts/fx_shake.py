#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("רעידת מצלמה: רציפה (מצלמת יד) או מכות ברגעים מסוימים")
    ap.add_argument("--mode", choices=["impact", "handheld"], default="impact", help="impact: מכה ברגע מסוים. handheld: תנועת יד רציפה")
    ap.add_argument("--at", type=v.times, default="1", help="זמני המכות, למשל 1.2,4")
    ap.add_argument("--strength", type=v.unit, default=0.4, help="עוצמה 0-1")
    ap.add_argument("--decay", type=v.positive, default=0.5, help="משך הדעיכה של מכה בשניות")
    return ap


def main(a):
    i = v.video_info(a.input)
    s = a.strength * .05
    if a.mode == "handheld":
        z = 1 + 4 * s
        x = f"{s}*(0.6*sin(T*2.1)+0.3*sin(T*5.3+1)+0.1*sin(T*13))"
        y = f"{s}*(0.6*cos(T*1.7+2)+0.3*sin(T*4.6)+0.1*cos(T*11))"
    else:
        e = "(" + v.pulse(a.at, a.decay) + ")"
        z, x, y = f"1+{4 * s}*{e}", f"{s}*{e}*sin(T*71)", f"{s}*{e}*cos(T*83)"
    v.ff(a, [a.input], v.head(0, i) + "," + v.camera(i, str(z), x, y) + "[v]", amap="0:a?")


if __name__ == "__main__":
    main(build_parser().parse_args())
