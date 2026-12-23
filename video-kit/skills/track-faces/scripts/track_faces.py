#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

import tracking


def build_parser():
    ap = v.parser("זיהוי כל הפנים בסרטון וטשטוש שלהן לשמירה על פרטיות")
    ap.add_argument("--mode", choices=["blur", "pixelate", "black"], default="blur", help="אופן ההסתרה")
    ap.add_argument("--pad", type=v.unit, default=0.25, help="הרחבת האזור סביב הפנים 0-1")
    ap.add_argument("--confidence", type=v.unit, default=0.5, help="סף הזיהוי. נמוך יותר מזהה יותר פנים")
    ap.add_argument("--hold", type=v.positive, default=0.5, help="כמה שניות להמשיך לטשטש כשהזיהוי אובד לרגע")
    return ap


def link(det, hold):
    """חיבור זיהויים לרצפים, השלמת חורים והארכה לפני ואחרי. מחזיר רשימת אזורים לכל פריים"""
    tr = []
    for n, bs in enumerate(det):
        free = [t for t in tr if n - t[-1][0] <= 2 * hold]
        for b in bs:
            m = max(free, key=lambda t: tracking.iou(t[-1][1], b), default=None)
            if m is not None and tracking.iou(m[-1][1], b) > .1:
                m.append((n, b)); free = [t for t in free if t is not m]
            else:
                tr.append([(n, b)])
    out = [[] for _ in det]
    for t in tr:
        for (p, b), (q, c) in zip(t, t[1:]):
            for k in range(p, q):
                u = (k - p) / (q - p)
                out[k].append([x + (y - x) * u for x, y in zip(b, c)])
        for k in range(max(0, t[0][0] - hold), t[0][0]):
            out[k].append(t[0][1])
        for k in range(t[-1][0], min(len(det), t[-1][0] + hold + 1)):
            out[k].append(t[-1][1])
    return out


def hide(f, b, mode, pad):
    import cv2, numpy as np
    H, W = f.shape[:2]
    x, y, w, h = b[0] - b[2] * pad, b[1] - b[3] * pad, b[2] * (1 + 2 * pad), b[3] * (1 + 2 * pad)
    x0, y0, x1, y1 = max(0, int(x)), max(0, int(y)), min(W, int(x + w) + 1), min(H, int(y + h) + 1)
    if x1 - x0 < 2 or y1 - y0 < 2:
        return f
    r = f[y0:y1, x0:x1]
    if mode == "black":
        q = np.zeros_like(r)
    else:
        # הקטנה ל-8 נקודות מוחקת את המידע באמת, ואי אפשר לשחזר את הפנים
        s = cv2.resize(r, (8, 8), interpolation=cv2.INTER_AREA)
        q = cv2.resize(s, r.shape[1::-1], interpolation=cv2.INTER_NEAREST if mode == "pixelate" else cv2.INTER_CUBIC)
    m = np.zeros(r.shape[:2], np.uint8)
    cv2.ellipse(m, (int(x + w / 2) - x0, int(y + h / 2) - y0), (int(w / 2) + 1, int(h / 2) + 1), 0, 0, 360, 255, -1)
    f[y0:y1, x0:x1][m > 0] = q[m > 0]
    return f


def main(a):
    v.need("cv2")
    i = v.video_info(a.input)
    v.outpath(a, a.input)
    if a.dry_run:
        return v.process(a, a.input, i, None)
    print("שלב 1 מתוך 2: זיהוי פנים", file=sys.stderr)
    ff = v.FaceFinder(i.w, i.h, a.confidence)
    det = [[b for b, _ in ff(f)] for f in v.frames(a.input, i, dur=5 if a.preview else None)]
    if not any(det):
        v.die("לא זוהו פנים בסרטון. אפשר להוריד את --confidence, או לסמן אזור עם /track-object --box ו---effect blur")
    zones = link(det, max(1, round(a.hold * i.fps)))

    def fn(f, n, t):
        f = f.copy()
        for b in zones[n] if n < len(zones) else []:
            hide(f, b, a.mode, a.pad)
        return f
    v.process(a, a.input, i, fn)
    print("חשוב לצפות בתוצאה עד הסוף ולוודא שאף פנים לא נשארו גלויות לפני פרסום.")


if __name__ == "__main__":
    main(build_parser().parse_args())
