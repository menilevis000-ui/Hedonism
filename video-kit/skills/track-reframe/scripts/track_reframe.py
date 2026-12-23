#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

import tracking


def build_parser():
    ap = v.parser("המרת סרטון ליחס אחר (למשל רוחבי לאנכי) תוך מעקב אחר הדמות")
    ap.add_argument("--size", type=v.size, default="1080x1920", help="גודל היעד: 1080x1920 לסטורי, 1080x1080 לריבוע")
    ap.add_argument("--follow", default="face", help="אחר מי לעקוב: face, person, car, dog...")
    ap.add_argument("--box", type=v.bbox, help="סימון ידני x,y,w,h במקום זיהוי אוטומטי")
    ap.add_argument("--smooth", type=v.positive, default=0.8, help="חלקות התנועה בשניות. גבוה = מצלמה רגועה יותר")
    ap.add_argument("--zoom", type=v.positive, default=1.0, help="התקרבות נוספת (1 ללא)")
    return ap


def window(cx, cy, W, H, tw, th, zoom=1.0):
    """חלון חיתוך ביחס היעד, ממורכז על הדמות ובתוך גבולות הפריים"""
    k = min(W / tw, H / th) / max(1, zoom)
    w, h = tw * k, th * k
    return min(max(cx - w / 2, 0), W - w), min(max(cy - h / 2, 0), H - h), w, h


def main(a):
    cv2, np = v.need("cv2", "numpy")
    if not a.box and a.follow != "face" and a.follow not in v.COCO:
        v.die(f"סוג לא מוכר: {a.follow}")
    i = v.video_info(a.input)
    tw, th = a.size
    v.outpath(a, a.input)
    if a.dry_run:
        return v.process(a, a.input, i, None, (tw, th))
    print("שלב 1 מתוך 2: מעקב", file=sys.stderr)
    bx, _ = tracking.follow(a.input, i, a.box, None if a.box else a.follow, sigma=0, dur=5 if a.preview else None)
    c = np.stack([v.smooth(bx[:, 0] + bx[:, 2] / 2, a.smooth * i.fps / 2), v.smooth(bx[:, 1] + bx[:, 3] / 2, a.smooth * i.fps / 2)], 1)

    def fn(f, n, t):
        x, y, w, h = window(*c[min(n, len(c) - 1)], i.w, i.h, tw, th, a.zoom)
        s = tw / w
        return cv2.warpAffine(f, np.float32([[s, 0, -x * s], [0, s, -y * s]]), (tw, th), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    v.process(a, a.input, i, fn, (tw, th))


if __name__ == "__main__":
    main(build_parser().parse_args())
