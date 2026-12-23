#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("גליץ' דיגיטלי: פיצול צבעים, פסים מוזזים ורעש")
    ap.add_argument("--at", type=v.times, help="זמני הגליץ', למשל 1.5,3,7. ללא ערך: פעם ב-2 שניות")
    ap.add_argument("--length", type=v.positive, default=0.35, help="משך כל גליץ' בשניות")
    ap.add_argument("--always", action="store_true", help="גליץ' רציף לאורך כל הסרטון")
    ap.add_argument("--intensity", type=v.unit, default=0.6, help="עוצמה 0-1")
    ap.add_argument("--scanlines", action="store_true", help="הוספת קווי סריקה")
    ap.add_argument("--seed", type=int, default=1, help="מספר אחר יוצר דפוס אחר")
    return ap


def effect(f, i, k, seed, scan=False):
    """k: עוצמה 0-1. התבנית מתחלפת כל 2 פריימים"""
    import numpy as np
    r = np.random.default_rng([seed, i // 2])
    h, w = f.shape[:2]
    o = f.copy()
    s = max(1, int(w * .025 * k * r.uniform(.4, 1)))
    o[:, s:, 2] = f[:, :-s, 2]
    o[:, :-s, 0] = f[:, s:, 0]
    for _ in range(int(3 + 14 * k)):
        y = int(r.integers(0, h))
        t = int(r.integers(2, max(3, h // 14)))
        o[y:y + t] = np.roll(o[y:y + t], int(r.normal(0, w * .09 * k)), 1)
    for _ in range(int(4 * k)):
        bh, bw = max(1, h // 40), max(1, w // 6)
        y, x = int(r.integers(0, max(1, h - bh))), int(r.integers(0, max(1, w - bw)))
        o[y:y + bh, x:x + bw] = o[y:y + bh, x:x + bw, ::-1] ^ 0x40
    if scan:
        o[::3] = o[::3] // 10 * 7
    return o


def main(a):
    i = v.video_info(a.input)
    at = a.at or [t * 2.0 + 1 for t in range(int(i.dur / 2) + 1)]

    def fn(f, n, t):
        if a.always or any(q <= t < q + a.length for q in at):
            return effect(f, n, a.intensity, a.seed, a.scanlines)
        return f
    v.process(a, a.input, i, fn)


if __name__ == "__main__":
    main(build_parser().parse_args())
