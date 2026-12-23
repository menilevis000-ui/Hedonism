#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("חיתוך אוטומטי של שתיקות ורגעים מתים בסרטון דיבור")
    ap.add_argument("--threshold", type=float, default=-35, help="מתחת לעוצמה הזו (dB) נחשב שקט. סביבה רועשת: -28")
    ap.add_argument("--min-silence", type=v.positive, default=0.6, help="לחתוך רק שתיקות ארוכות מזה, בשניות")
    ap.add_argument("--pad", type=float, default=0.12, help="מרווח שנשאר לפני ואחרי דיבור, בשניות")
    ap.add_argument("--punch", action="store_true", help="זום קל לסירוגין בין קטעים, להסתרת הקפיצות")
    return ap


def keep(sil, dur, pad, least=.2):
    """הקטעים שנשארים, מתוך רשימת השתיקות"""
    out, p = [], 0.0
    for s, e in sil:
        e = dur if e is None else e
        a, b = s + (pad if s > 0 else 0), e - (pad if e < dur - .01 else 0)
        if b - a < .05:
            continue
        if a - p >= least:
            out.append((p, a))
        p = b
    if dur - p >= least:
        out.append((p, dur))
    return out


def main(a):
    i = v.video_info(a.input)
    if not i.audio:
        v.die("אין שמע בסרטון, ולכן אי אפשר לזהות שתיקות")
    seg = [(0, 2), (3, 5)] if a.dry_run and v.os.environ.get("VKIT_FAKE_PROBE") else keep(v.silences(a.input, a.threshold, a.min_silence), i.dur, a.pad)
    if not seg:
        v.die("כל הסרטון נחשב שקט. יש להוריד את --threshold, למשל -45")
    left = sum(e - s for s, e in seg)
    print(f"{len(seg)} קטעים, {i.dur:.1f} -> {left:.1f} שניות", file=sys.stderr)
    g = v.concat_graph([(0, s, e - s) for s, e in seg], [i], i.w, i.h, i.fps)
    if a.punch:
        for k in range(1, len(seg), 2):
            g = g.replace(f"format=yuv420p,tpad=stop_mode=clone:stop_duration=1,trim=0:{seg[k][1] - seg[k][0]:.3f},setpts=PTS-STARTPTS[v{k}]",
                          f"format=yuv420p,crop=iw/1.1:ih/1.1,scale={i.w}:{i.h}:flags=lanczos,setsar=1,tpad=stop_mode=clone:stop_duration=1,trim=0:{seg[k][1] - seg[k][0]:.3f},setpts=PTS-STARTPTS[v{k}]")
    v.ff(a, [a.input], g, amap="[a]")


if __name__ == "__main__":
    main(build_parser().parse_args())
