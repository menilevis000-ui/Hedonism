#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("התאמת הצבעים של סרטון לצבעים של סרטון או תמונה אחרים")
    ap.add_argument("--ref", required=True, help="סרטון או תמונה עם הצבעים הרצויים")
    ap.add_argument("--intensity", type=v.unit, default=0.8, help="עוצמה 0-1")
    ap.add_argument("--save-lut", help="שמירת ההתאמה כקובץ .cube לשימוש חוזר ב-/color-grade")
    return ap


def stats(path):
    import cv2, numpy as np
    i = v.video_info(path)
    w = max(2, round(160 * i.w / i.h / 2) * 2)
    fr = [cv2.cvtColor(f.astype(np.float32) / 255, cv2.COLOR_BGR2Lab).reshape(-1, 3)
          for f in v.frames(path, i, w, 160, fps=min(4, max(.05, 20 / max(i.dur, 1))))]
    p = np.concatenate(fr)
    return p.mean(0), p.std(0)


def cube(src, ref, k, n=33):
    """התאמת ממוצע ופיזור במרחב Lab, כטבלת LUT"""
    import cv2, numpy as np
    g = np.linspace(0, 1, n, dtype=np.float32)
    b, gr, r = np.meshgrid(g, g, g, indexing="ij")
    bgr = np.stack([b, gr, r], -1).reshape(1, -1, 3)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2Lab)
    ratio = np.clip(ref[1] / np.maximum(src[1], 1e-3), .5, 2)
    o = cv2.cvtColor(((lab - src[0]) * ratio + ref[0]).astype(np.float32), cv2.COLOR_Lab2BGR)
    o = np.clip(bgr + (o - bgr) * k, 0, 1)[0]
    return f"LUT_3D_SIZE {n}\n" + "\n".join(f"{q[2]:.5f} {q[1]:.5f} {q[0]:.5f}" for q in o) + "\n"


def main(a):
    v.need("cv2")
    i = v.video_info(a.input)
    p = Path(a.save_lut).resolve() if a.save_lut else v.tmpfile(".cube")
    if a.dry_run:
        import numpy as np
        if a.save_lut:
            p = v.tmpfile(".cube")
        p.write_text(cube((np.zeros(3), np.ones(3)), (np.zeros(3), np.ones(3)), 1, 2))
    else:
        v.outpath(a, a.input)
        if a.save_lut and p.exists() and not a.overwrite:
            v.die(f"הקובץ {p} כבר קיים")
        p.write_text(cube(stats(a.input), stats(a.ref), a.intensity))
    v.ff(a, [a.input], v.head(0, i, fmt="gbrp") + f",lut3d=file={v.esc(p)}:interp=tetrahedral,format=yuv420p[v]", amap="0:a?")


if __name__ == "__main__":
    main(build_parser().parse_args())
