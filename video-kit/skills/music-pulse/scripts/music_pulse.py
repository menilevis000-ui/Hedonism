#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("התמונה פועמת בקצב המוזיקה: זום, הבזק או פיצול צבעים בכל פעימה")
    ap.add_argument("--music", help="קובץ שיר לניתוח. ללא ערך: השמע שבתוך הסרטון")
    ap.add_argument("--effect", choices=["zoom", "flash", "rgb", "all"], default="zoom", help="האפקט בכל פעימה")
    ap.add_argument("--strength", type=v.unit, default=0.5, help="עוצמה 0-1")
    ap.add_argument("--every", type=int, default=1, help="בכל כמה פעימות")
    ap.add_argument("--ranges", type=v.ranges, help="טווחי זמן. ללא ערך: כל הסרטון")
    return ap


def effect(f, e, kind):
    """e: עוצמה רגעית 0-1"""
    import cv2, numpy as np
    h, w = f.shape[:2]
    if e < .01:
        return f
    if kind in ("zoom", "all"):
        z = 1 + .12 * e
        f = cv2.warpAffine(f, np.float32([[z, 0, w / 2 * (1 - z)], [0, z, h / 2 * (1 - z)]]), (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    if kind in ("rgb", "all"):
        s = int(w * .014 * e)
        if s:
            o = f.copy()
            o[:, s:, 2], o[:, :-s, 0] = f[:, :-s, 2], f[:, s:, 0]
            f = o
    if kind in ("flash", "all"):
        f = cv2.addWeighted(f, 1 - .35 * e, np.full_like(f, 255), .35 * e, 0)
    return f


def main(a):
    v.need("cv2")
    i = v.video_info(a.input)
    if a.every < 1:
        v.die("--every חייב להיות 1 לפחות")
    if not a.music and not i.audio:
        v.die("אין שמע בסרטון. יש לציין --music")
    if a.dry_run:
        ts = []
    else:
        import numpy as np
        bpm, ts, st = v.beats(v.audio(a.music or a.input))
        gap = 60 / bpm * a.every
        if a.effect in ("flash", "all") and gap < 1 / 3:
            v.die("הבזקים מהירים מ-3 בשנייה מסוכנים לרגישים לאור. יש להגדיל את --every")
        ts = np.asarray(ts)[::a.every]
        print(f"קצב: {bpm:.1f} BPM", file=sys.stderr)

    def fn(f, n, t):
        import numpy as np
        k = np.searchsorted(ts, t + 1e-6) - 1
        if k < 0 or not v.in_ranges(t, a.ranges):
            return f
        return effect(f, a.strength * max(0, 1 - (t - ts[k]) / .28) ** 2, a.effect)
    v.process(a, a.input, i, fn)
    if a.music and not a.dry_run:
        print("השיר שימש לניתוח בלבד. להוספתו לסרטון: /music-mix")


if __name__ == "__main__":
    main(build_parser().parse_args())
