#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("מראה קלטת VHS ישנה: צבע מרוח, רעש, קפיצות ותאריך על המסך")
    ap.add_argument("--intensity", type=v.unit, default=0.6, help="עוצמת הבלאי 0-1")
    ap.add_argument("--stamp", default="", help="כיתוב מצלמה באנגלית ובמספרים, למשל 'PLAY 12.08.1994'")
    ap.add_argument("--tracking", action="store_true", help="פס הפרעה שעובר על המסך")
    ap.add_argument("--seed", type=int, default=1, help="מספר אחר יוצר דפוס אחר")
    return ap


def effect(f, n, t, k, seed, stamp="", tracking=False):
    import cv2, numpy as np
    r = np.random.default_rng([seed, n])
    h, w = f.shape[:2]
    y = cv2.cvtColor(f, cv2.COLOR_BGR2YCrCb)
    lw = max(8, int(w / (1 + 1.6 * k)))
    lum = cv2.resize(cv2.resize(y[..., 0], (lw, h), interpolation=cv2.INTER_AREA), (w, h)).astype(np.float32)
    ch = cv2.resize(cv2.resize(y[..., 1:], (max(4, int(w / (2 + 14 * k))), max(4, h // 2)), interpolation=cv2.INTER_AREA), (w, h))
    ch = np.roll(ch, int(w * .008 * k), 1).astype(np.float32)
    lum = lum * .9 + 16 + cv2.resize(r.normal(0, 16 * k, (max(1, h // 2), max(1, w // 3))).astype(np.float32), (w, h))
    out = np.dstack([lum, 128 + (ch - 128) * 1.15])
    ys = np.arange(h, dtype=np.float32)
    off = np.sin(ys / h * 9 + t * 5) * w * .0015 * k + np.repeat(r.normal(0, w * .0012 * k, h // 4 + 1), 4)[:h]
    foot = ys > h * .97
    off = off + foot * (ys - h * .97) * 2.5 * k
    if tracking:
        c = (t * .23 % 1.3 - .15) * h
        band = np.exp(-((ys - c) / (h * .02)) ** 2)
        off = off + band * w * .05
        out[..., 0] += (band[:, None] * r.random((h, w)) * 120)
    mx = np.tile(np.arange(w, dtype=np.float32), (h, 1)) - off[:, None].astype(np.float32)
    out = cv2.remap(out.astype(np.float32), mx, np.repeat(ys[:, None], w, 1), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    o = cv2.cvtColor(np.clip(out, 0, 255).astype(np.uint8), cv2.COLOR_YCrCb2BGR)
    if stamp:
        s = min(w, h) / 600
        p = (int(w * .06), int(h * .92))
        cv2.putText(o, stamp, (p[0] + 2, p[1] + 2), cv2.FONT_HERSHEY_DUPLEX, s, (0, 0, 0), max(1, round(3 * s)), cv2.LINE_AA)
        cv2.putText(o, stamp, p, cv2.FONT_HERSHEY_DUPLEX, s, (235, 235, 235), max(1, round(2 * s)), cv2.LINE_AA)
    return o


def main(a):
    if not a.stamp.isascii():
        v.die("הכיתוב ב---stamp תומך באנגלית ובמספרים. לעברית יש להשתמש ב-/text-title")
    i = v.video_info(a.input)
    v.need("cv2")
    v.process(a, a.input, i, lambda f, n, t: effect(f, n, t, a.intensity, a.seed, a.stamp, a.tracking))


if __name__ == "__main__":
    main(build_parser().parse_args())
