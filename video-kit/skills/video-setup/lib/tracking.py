"""מעקב אחר אובייקט או פנים לאורך כל הסרטון. מחזיר [x,y,w,h] לכל פריים."""
import json
from pathlib import Path
import vlib as v


def iou(a, b):
    x = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    y = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    return x * y / (a[2] * a[3] + b[2] * b[3] - x * y + 1e-9)


def pick(cands, last, w, h):
    """בתחילה: הגדול והבטוח ביותר. בהמשך: הקרוב ביותר למיקום הקודם"""
    if not cands:
        return None
    if last is None:
        return max(cands, key=lambda c: c[1] * (c[0][2] * c[0][3]) ** .5)[0]
    def near(c):
        b = c[0]
        d = ((b[0] + b[2] / 2 - last[0] - last[2] / 2) / w) ** 2 + ((b[1] + b[3] / 2 - last[1] - last[3] / 2) / h) ** 2
        return iou(b, last) - 2 * d ** .5
    q = max(cands, key=near)
    return q[0] if near(q) > -0.5 else None


def follow(path, inf, box=None, detect=None, every=5, dur=None, sigma=3, start=0.0):
    """box: אזור התחלתי. detect: 'face' או סוג מ-COCO"""
    cv2, np = v.need("cv2", "numpy")
    k = min(1, 720 / max(inf.w, inf.h))
    w, h = max(2, round(inf.w * k)), max(2, round(inf.h * k))
    det = None
    if detect:
        det = v.FaceFinder(w, h) if detect == "face" else v.Detector(detect)
    out, tr, last = [], None, None
    for i, f in enumerate(v.frames(path, inf, w, h, dur=dur)):
        b = None
        if box and tr is None and i >= round(start * inf.fps):
            b = [q * k for q in v.abs_box(box, inf.w, inf.h)]
            tr = cv2.TrackerCSRT_create()
            tr.init(f, [int(round(q)) for q in b])
        elif det and (i % every == 0 or tr is None):
            b = pick(det(f), last, w, h)
            if b:
                x0, y0 = max(0, b[0]), max(0, b[1])
                b = [x0, y0, min(w, b[0] + b[2]) - x0, min(h, b[1] + b[3]) - y0]
                if min(b[2:]) >= 4:
                    tr = cv2.TrackerCSRT_create()
                    tr.init(f, [int(round(q)) for q in b])
                else:
                    b = None
            elif i % (every * 6) == 0:
                tr = None  # האובייקט יצא מהפריים
        if b is None and tr is not None:
            ok, q = tr.update(f)
            b = list(q) if ok else None
        last = b or last
        out.append([q / k for q in b] if b else None)
    if not any(out):
        v.die("האובייקט לא נמצא בסרטון. אפשר לסמן אזור ידנית עם --box")
    seen = [b is not None for b in out]
    full = v.fill_gaps(out)
    return np.stack([v.smooth(full[:, c], sigma) for c in range(4)], 1), seen


def save(path, inf, boxes, seen):
    Path(path).write_text(json.dumps({"width": inf.w, "height": inf.h, "fps": inf.fps, "visible": seen,
                                      "boxes": [[round(float(q), 2) for q in b] for b in boxes]}), "utf-8")


def load(path, inf):
    import numpy as np
    j = json.loads(Path(path).read_text("utf-8"))
    if abs(j["fps"] - inf.fps) > .05:
        v.die("קובץ המעקב נוצר מסרטון בקצב פריימים אחר")
    return np.array(j["boxes"]) * np.array([inf.w / j["width"], inf.h / j["height"]] * 2), j["visible"]
