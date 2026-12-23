#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

# כמות יחסית, גודל, מהירות אנכית, סחיפה, צבע, טשטוש
KINDS = {"snow": (260, .0045, .10, .03, "FFFFFF", 1), "rain": (420, .0018, 1.3, .06, "BFD4FF", 0), "embers": (140, .0032, -.16, .05, "FF7A1E", 1),
         "dust": (120, .0028, -.015, .03, "FFF1D0", 1), "confetti": (170, .0075, .26, .06, None, 0), "sparks": (130, .0024, -.45, .16, "FFD27A", 0),
         "bubbles": (45, .014, -.12, .03, "CFEFFF", 0)}


def build_parser():
    ap = v.parser("חלקיקים מעל הסרטון: שלג, גשם, גחלים, אבק, קונפטי, ניצוצות, בועות")
    ap.add_argument("--kind", choices=list(KINDS), default="embers", help="סוג החלקיקים")
    ap.add_argument("--amount", type=v.positive, default=1.0, help="כמות יחסית (1 רגיל, 2 כפול)")
    ap.add_argument("--color", type=v.color, help="צבע אחר מברירת המחדל")
    ap.add_argument("--speed", type=v.positive, default=1.0, help="מהירות יחסית")
    ap.add_argument("--ranges", type=v.ranges, help="טווחי זמן, למשל 0-3,6-9. ללא ערך: כל הסרטון")
    ap.add_argument("--seed", type=int, default=1, help="מספר אחר יוצר פיזור אחר")
    return ap


class Field:
    def __init__(s, kind, w, h, amount=1, color=None, speed=1, seed=1):
        import numpy as np
        r = np.random.default_rng(seed)
        n, sz, s.vy, s.dr, col, s.blur = KINDS[kind]
        s.kind, s.w, s.h = kind, w, h
        n = max(1, int(n * min(amount, 20)))
        s.x, s.y, s.ph = r.random(n), r.random(n), r.random(n) * 6.283
        s.z = r.uniform(.4, 1.4, n)
        s.vy *= speed
        s.r = np.maximum(1, sz * min(w, h) * 1.4 * s.z)
        hexs = [color or col] if (color or col) else ["FF2D75", "FFD23F", "3BCEAC", "0EAD69", "4D7CFE", "FF7A1E"]
        pal = np.array([[int(c[k:k + 2], 16) for k in (4, 2, 0)] for c in hexs])
        s.c = pal[r.integers(0, len(pal), n)]

    def layer(s, t):
        import cv2, numpy as np
        L = np.zeros((s.h, s.w, 3), np.uint8)
        A = np.zeros((s.h, s.w), np.uint8)
        y = ((s.y + s.vy * s.z * t) % 1.1 - .05) * s.h
        x = ((s.x + s.dr * np.sin(t * 1.3 + s.ph) + s.dr * .3 * t) % 1.1 - .05) * s.w
        fl = np.ones(len(x)) if s.kind in ("confetti", "rain", "snow") else .35 + .65 * np.abs(np.sin(t * 3 * s.z + s.ph))
        for k in range(len(x)):
            p, rr, c = (int(x[k]), int(y[k])), s.r[k], tuple(int(q) for q in s.c[k])
            al = int(255 * fl[k] * min(1, .35 + .65 * s.z[k]))
            th = max(1, int(rr))
            if s.kind in ("rain", "sparks"):
                e = (int(x[k] - s.dr * .4 * s.w * .1), int(y[k] - np.sign(s.vy) * rr * 14))
                cv2.line(L, p, e, c, th, cv2.LINE_AA); cv2.line(A, p, e, al, th, cv2.LINE_AA)
            elif s.kind == "confetti":
                an = t * 200 * s.z[k] + s.ph[k] * 57
                bx = cv2.boxPoints((p, (rr * 2, max(1, rr * abs(np.cos(t * 5 * s.z[k] + s.ph[k])))), an)).astype(np.int32)
                cv2.fillConvexPoly(L, bx, c, cv2.LINE_AA); cv2.fillConvexPoly(A, bx, 255, cv2.LINE_AA)
            elif s.kind == "bubbles":
                cv2.circle(L, p, int(rr) + 2, c, -1); cv2.circle(A, p, int(rr), al, max(1, int(rr / 8)), cv2.LINE_AA)
            else:
                cv2.circle(L, p, int(rr) + 3, c, -1); cv2.circle(A, p, th, al, -1, cv2.LINE_AA)
        if s.blur:
            q = max(1.0, s.r.mean() * .5)
            A = np.maximum(cv2.GaussianBlur(A, (0, 0), q), (cv2.GaussianBlur(A, (0, 0), q * 4) * 1.2).clip(0, 255).astype(np.uint8))
            L = cv2.dilate(L, np.ones((3, 3), np.uint8), iterations=int(q * 4) + 1)
        return L, A

    def draw(s, f, t, k=1.0):
        import numpy as np
        L, A = s.layer(t)
        a = (A.astype(np.float32) * (k / 255))[..., None]
        return (f * (1 - a) + L * a).astype(np.uint8)


def main(a):
    v.need("cv2")
    i = v.video_info(a.input)
    p = Field(a.kind, i.w, i.h, a.amount, a.color, a.speed, a.seed)

    def fn(f, n, t):
        if not v.in_ranges(t, a.ranges):
            return f
        k = 1.0
        if a.ranges:
            s, e = next(r for r in a.ranges if r[0] <= t <= r[1])
            k = min(1, (t - s) / .4, (e - t) / .4)
        return p.draw(f, t, k)
    v.process(a, a.input, i, fn)


if __name__ == "__main__":
    main(build_parser().parse_args())
