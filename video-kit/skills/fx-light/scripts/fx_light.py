#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("אפקטי אור: דליפות אור, הבזק עדשה וסטרוב")
    ap.add_argument("--style", choices=["leak", "flare", "strobe"], default="leak", help="leak: דליפת אור צבעונית. flare: הבזק עדשה נע. strobe: הבהובים")
    ap.add_argument("--color", type=v.color, default="FF8A3C", help="צבע האור")
    ap.add_argument("--intensity", type=v.unit, default=0.6, help="עוצמה 0-1")
    ap.add_argument("--ranges", type=v.ranges, help="טווחי זמן, למשל 0-2,5-7. ללא ערך: כל הסרטון")
    ap.add_argument("--rate", type=v.positive, default=3.0, help="הבהובים לשנייה ב-strobe (עד 3, מטעמי בטיחות לרגישים לאור)")
    return ap


def light(style, t, w, h, col, rate=3):
    """שכבת אור ברזולוציה נמוכה, ערכים 0-1"""
    import numpy as np
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    x, y = x / w, y / h
    c = np.array(col, np.float32)
    if style == "strobe":
        return np.full((h, w, 3), 1.0 if t * rate % 1 < .25 else 0.0, np.float32)
    if style == "leak":
        o = np.zeros((h, w, 3), np.float32)
        for k in range(3):
            cx = .5 + .65 * np.sin(t * (.35 + .13 * k) + k * 2.1)
            cy = .5 + .6 * np.cos(t * (.27 + .1 * k) + k * 1.3)
            b = np.exp(-(((x - cx) / .38) ** 2 + ((y - cy) / .5) ** 2) * 2) * (.6 + .4 * np.sin(t * 1.7 + k))
            o += b[..., None] * np.roll(c, 0) * np.array([1 - .25 * k, 1, 1], np.float32)
        return o
    cx, cy, asp = .5 + .45 * np.sin(t * .6), .28 + .08 * np.sin(t * .4), w / h
    d = np.hypot((x - cx) * asp, y - cy)
    o = np.exp(-d * 9)[..., None] * (c * .5 + .5)
    o = o + (np.exp(-np.abs(y - cy) * 90) * np.exp(-np.abs(x - cx) * 3))[..., None] * c
    for k, q in enumerate((.35, .7, 1.3, 1.7)):
        gx, gy = cx + (.5 - cx) * q, cy + (.5 - cy) * q
        r = np.hypot((x - gx) * asp, y - gy)
        o += (np.clip(1 - r / (.03 + .02 * k), 0, 1) ** .5 * .22)[..., None] * c[[(k + j) % 3 for j in range(3)]]
    return o


def main(a):
    cv2, np = v.need("cv2", "numpy")
    i = v.video_info(a.input)
    if a.rate > 3:
        v.die("--rate מוגבל ל-3 הבהובים לשנייה: מעל זה קיים סיכון לרגישים לאור")
    col = [int(a.color[k:k + 2], 16) / 255 for k in (4, 2, 0)]
    lh = 180
    lw = max(2, round(i.w * lh / i.h))

    def fn(f, n, t):
        if not v.in_ranges(t, a.ranges):
            return f
        s = 1.0
        if a.ranges and a.style != "strobe":  # כניסה ויציאה רכות
            p, q = next(r for r in a.ranges if r[0] <= t <= r[1])
            s = min(1, (t - p) / .3, (q - t) / .3)
        m = cv2.resize(np.clip(light(a.style, t, lw, lh, col, a.rate) * a.intensity * s, 0, 1), (i.w, i.h))
        return (255 - (255 - f.astype(np.float32)) * (1 - m)).astype(np.uint8)
    v.process(a, a.input, i, fn)


if __name__ == "__main__":
    main(build_parser().parse_args())
