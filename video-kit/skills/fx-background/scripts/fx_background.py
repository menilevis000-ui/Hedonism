#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("הפרדת אנשים מהרקע בבינה מלאכותית, בלי מסך ירוק")
    ap.add_argument("--mode", choices=["blur", "color", "image", "gray", "transparent"], default="blur",
                    help="blur: טשטוש רקע. color: צבע אחיד. image: תמונה או וידאו. gray: רקע שחור-לבן. transparent: קובץ mov שקוף")
    ap.add_argument("--bg", help="צבע RRGGBB או נתיב לתמונה/וידאו, לפי המצב")
    ap.add_argument("--blur", type=v.unit, default=0.5, help="עוצמת טשטוש הרקע 0-1")
    return ap


class Matte:
    """RobustVideoMatting: מסכה יציבה לאורך זמן"""
    def __init__(s, w, h):
        import numpy as np
        ort = v.need("onnxruntime")
        s.net = ort.InferenceSession(str(v.model("rvm_mobilenetv3_fp32.onnx")), providers=["CPUExecutionProvider"])
        s.rec = [np.zeros((1, 1, 1, 1), np.float32)] * 4
        k = min(1, 1280 / max(w, h))
        s.size = (max(32, round(w * k)), max(32, round(h * k)))
        s.ratio = np.array([min(1.0, 512 / max(s.size))], np.float32)

    def __call__(s, f):
        import cv2, numpy as np
        x = cv2.resize(f, s.size, interpolation=cv2.INTER_AREA)[..., ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255
        o = s.net.run(None, {"src": x, "downsample_ratio": s.ratio, **{f"r{k + 1}i": r for k, r in enumerate(s.rec)}})
        s.rec = o[2:6]
        return cv2.resize(o[1][0, 0], (f.shape[1], f.shape[0]))


def main(a):
    cv2, np = v.need("cv2", "numpy")
    i = v.video_info(a.input)
    if a.mode in ("color", "image") and not a.bg:
        v.die("המצב הזה דורש --bg")
    still, gen = None, None
    if a.mode == "color":
        c = v.color(a.bg)
        still = np.full((i.h, i.w, 3), [int(c[k:k + 2], 16) for k in (4, 2, 0)], np.uint8)
    elif a.mode == "image" and not a.dry_run:
        bi = v.video_info(a.bg)

        def cover(f):
            k = max(i.w / f.shape[1], i.h / f.shape[0])
            r = cv2.resize(f, (max(i.w, round(f.shape[1] * k)), max(i.h, round(f.shape[0] * k))), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
            y, x = (r.shape[0] - i.h) // 2, (r.shape[1] - i.w) // 2
            return r[y:y + i.h, x:x + i.w]

        def loop():
            while True:
                for f in v.frames(a.bg, bi, fps=i.fps):
                    yield cover(f)
        gen = loop()
        if v.is_image(a.bg):
            still, gen = next(gen), None
    m = None if a.dry_run else Matte(i.w, i.h)

    def fn(f, n, t):
        al = m(f)
        if a.mode == "transparent":
            return np.dstack([f, (al * 255).astype(np.uint8)])
        if a.mode == "blur":
            # הדמות מוחלשת לפני הטשטוש כדי שלא תיווצר הילה סביבה
            w = np.clip(1 - al, .02, 1)[..., None]
            q = 1 + a.blur * min(i.w, i.h) / 40 / 4
            sm = lambda z: cv2.GaussianBlur(cv2.resize(z, (max(1, i.w // 4), max(1, i.h // 4)), interpolation=cv2.INTER_AREA), (0, 0), q)
            b = cv2.resize(sm((f * w).astype(np.float32)) / sm(w.astype(np.float32))[..., None], (i.w, i.h))
        elif a.mode == "gray":
            b = cv2.cvtColor(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        else:
            b = still if gen is None else next(gen)
        al = al[..., None]
        return np.clip(f * al + b * (1 - al), 0, 255).astype(np.uint8)
    v.process(a, a.input, i, fn, alpha=a.mode == "transparent")


if __name__ == "__main__":
    main(build_parser().parse_args())
