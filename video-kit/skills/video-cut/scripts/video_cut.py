#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("עריכה בסיסית: חיתוך, הסרת קטעים, קרופ, סיבוב והיפוך")
    ap.add_argument("--keep", type=v.ranges, help="הקטעים שיישארו, למשל 0:05-0:12,0:20-0:31")
    ap.add_argument("--remove", type=v.ranges, help="הקטעים שיימחקו")
    ap.add_argument("--crop", type=v.bbox, help="חיתוך התמונה x,y,w,h, בפיקסלים או 0-1")
    ap.add_argument("--rotate", type=int, choices=[0, 90, 180, 270], default=0, help="סיבוב עם כיוון השעון")
    ap.add_argument("--mirror", action="store_true", help="היפוך ימין-שמאל")
    return ap


def main(a):
    i = v.video_info(a.input)
    if a.keep and a.remove:
        v.die("יש לבחור --keep או --remove, לא את שניהם")
    seg = a.keep or [(0, i.dur)]
    if a.remove:
        seg, p = [], 0.0
        for s, e in sorted(a.remove):
            if s > p:
                seg.append((p, min(s, i.dur)))
            p = max(p, e)
        if p < i.dur:
            seg.append((p, i.dur))
    seg = [(s, min(e, i.dur)) for s, e in seg if min(e, i.dur) - s > .02]
    if not seg:
        v.die("לא נשאר וידאו אחרי החיתוך")
    f = []
    if a.crop:
        x, y, w, h = v.abs_box(a.crop, i.w, i.h)
        if x + w > i.w + 1 or y + h > i.h + 1:
            v.die(f"אזור הקרופ חורג מהפריים ({i.w}x{i.h})")
        f.append(f"crop={int(w) // 2 * 2}:{int(h) // 2 * 2}:{int(x)}:{int(y)}")
    f += {0: [], 90: ["transpose=clock"], 180: ["hflip,vflip"], 270: ["transpose=cclock"]}[a.rotate]
    if a.mirror:
        f.append("hflip")
    g = v.concat_graph([(0, s, e - s) for s, e in seg], [i], i.w, i.h, i.fps, with_audio=i.audio, vf="".join("," + q for q in f))
    v.ff(a, [a.input], g, amap="[a]" if i.audio else None)


if __name__ == "__main__":
    main(build_parser().parse_args())
