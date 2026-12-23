#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("זוהר: קווי ניאון סביב הדמויות או זוהר חלומי")
    ap.add_argument("--style", choices=["neon", "dream"], default="neon", help="neon: קווי מתאר זוהרים. dream: זוהר רך ובהיר")
    ap.add_argument("--color", type=v.color, default="FF2D75", help="צבע הניאון")
    ap.add_argument("--intensity", type=v.unit, default=0.7, help="עוצמה 0-1")
    ap.add_argument("--darken", type=v.unit, default=0.35, help="החשכת הרקע בסגנון neon, 0-1")
    ap.add_argument("--ranges", type=v.ranges, help="טווחי זמן. ללא ערך: כל הסרטון")
    return ap


def effect(f, style, col, k, dark):
    import cv2, numpy as np
    s = max(1.0, min(f.shape[:2]) / 180)
    x = f.astype(np.float32)
    if style == "dream":
        b = cv2.GaussianBlur(x, (0, 0), s * 3)
        return np.clip(255 - (255 - x) * (255 - b * k * .7) / 255, 0, 255).astype(np.uint8)
    e = cv2.Canny(cv2.GaussianBlur(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (0, 0), 1.6), 40, 110)
    e = cv2.dilate(e, np.ones((max(1, int(s / 2)),) * 2, np.uint8)).astype(np.float32) / 255
    g = cv2.GaussianBlur(e, (0, 0), s) * 1.2 + cv2.GaussianBlur(e, (0, 0), s * 4) * 1.6
    o = x * (1 - dark) + (g * k)[..., None] * np.array(col, np.float32) + (e * k * 190)[..., None]
    return np.clip(o, 0, 255).astype(np.uint8)


def main(a):
    v.need("cv2")
    i = v.video_info(a.input)
    col = [int(a.color[k:k + 2], 16) for k in (4, 2, 0)]
    v.process(a, a.input, i, lambda f, n, t: effect(f, a.style, col, a.intensity, a.darken) if v.in_ranges(t, a.ranges) else f)


if __name__ == "__main__":
    main(build_parser().parse_args())
