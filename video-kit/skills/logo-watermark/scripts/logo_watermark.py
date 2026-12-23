#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

POS = {"top-left": ("M", "M"), "top-right": ("W-w-M", "M"), "bottom-left": ("M", "H-h-M"), "bottom-right": ("W-w-M", "H-h-M"),
       "center": ("(W-w)/2", "(H-h)/2"), "top": ("(W-w)/2", "M"), "bottom": ("(W-w)/2", "H-h-M")}


def build_parser():
    ap = v.parser("הוספת לוגו קבוע (סימן מים) לסרטון")
    ap.add_argument("--logo", required=True, help="קובץ הלוגו (PNG שקוף מומלץ)")
    ap.add_argument("--pos", choices=list(POS), default="top-right", help="מיקום")
    ap.add_argument("--scale", type=v.unit, default=0.16, help="רוחב הלוגו ביחס לפריים 0-1")
    ap.add_argument("--opacity", type=v.unit, default=0.85, help="אטימות 0-1")
    ap.add_argument("--margin", type=v.unit, default=0.04, help="מרחק מהקצה ביחס לפריים")
    ap.add_argument("--ranges", type=v.ranges, help="טווחי זמן להצגה. ללא ערך: כל הסרטון")
    return ap


def main(a):
    i = v.video_info(a.input)
    x, y = (p.replace("M", str(round(a.margin * min(i.w, i.h)))) for p in POS[a.pos])
    g = (v.head(0, i) + f"[b];[1:v]format=rgba,scale={max(2, round(i.w * a.scale))}:-1:flags=lanczos,colorchannelmixer=aa={a.opacity}[l];"
         f"[b][l]overlay={x}:{y}{v.enable(a.ranges)},format=yuv420p[v]")
    v.ff(a, [a.input, a.logo], g, amap="0:a?")


if __name__ == "__main__":
    main(build_parser().parse_args())
