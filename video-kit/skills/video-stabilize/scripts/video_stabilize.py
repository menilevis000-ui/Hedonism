#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("ייצוב סרטון שצולם ביד רועדת")
    ap.add_argument("--strength", type=v.unit, default=0.5, help="עוצמת הייצוב 0-1")
    ap.add_argument("--zoom", type=float, default=0.0, help="זום נוסף באחוזים להסתרת שוליים")
    return ap


def main(a):
    i = v.video_info(a.input)
    v.outpath(a, a.input)
    p = v.tmpfile(".trf")
    n = v.head(0, i)
    print("שלב 1 מתוך 2: ניתוח תנועה", file=sys.stderr)
    v.execute(["ffmpeg", "-loglevel", "error", "-nostdin", "-y", "-i", a.input, "-filter_complex",
               n + f",vidstabdetect=shakiness={max(1, round(a.strength * 10))}:accuracy=15:result={v.esc(p)}[v]", "-map", "[v]", "-f", "null", "-"], a.dry_run)
    if a.dry_run:
        return
    v.ff(a, [a.input], n + f",vidstabtransform=input={v.esc(p)}:smoothing={round(10 + a.strength * 40)}:optzoom=1:zoom={a.zoom}:interpol=bicubic,unsharp=5:5:0.4[v]", amap="0:a?")


if __name__ == "__main__":
    main(build_parser().parse_args())
