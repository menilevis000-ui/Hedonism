#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("בחירה אוטומטית של הרגעים הטובים מסרטון ארוך")
    ap.add_argument("--duration", type=v.positive, default=30, help="אורך התוצאה בשניות")
    ap.add_argument("--clip", type=v.positive, default=3.0, help="אורך כל רגע בשניות")
    ap.add_argument("--list-only", action="store_true", help="הצגת הזמנים שנבחרו בלי ליצור סרטון")
    return ap


def choose(sc, dur, total, clip, step=.5):
    """בחירת חלונות לא חופפים עם הציון הגבוה ביותר, בסדר כרונולוגי"""
    import numpy as np
    n = max(1, round(clip / step))
    clip = min(clip, dur)
    c = [(float(np.mean(sc[k:k + n])), k * step) for k in range(max(1, len(sc) - n + 1)) if k * step + clip <= dur + .01] or [(0, 0.0)]
    out = []
    for q, t in sorted(c, reverse=True):
        if (len(out) + 1) * clip > total + .01 and out:
            break
        if all(abs(t - u) >= clip for u in out):
            out.append(t)
    return [(t, min(t + clip, dur)) for t in sorted(out)]


def main(a):
    i = v.video_info(a.input)
    seg = [(1, 4), (6, 9)] if a.dry_run else choose(v.interest(a.input, i), i.dur, a.duration, a.clip)
    for s, e in seg:
        print(f"{s:7.1f} - {e:.1f}", file=sys.stderr)
    if a.list_only:
        return
    v.ff(a, [a.input], v.concat_graph([(0, s, e - s) for s, e in seg], [i], i.w, i.h, i.fps), amap="[a]")


if __name__ == "__main__":
    main(build_parser().parse_args())
