#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

import tracking


def build_parser():
    ap = v.parser("מעקב אחר אובייקט והצמדת כיתוב, תמונה או אפקט אליו")
    ap.add_argument("--detect", help="מה לחפש אוטומטית: face, person, car, dog, sports_ball, cell_phone ועוד 75 סוגים")
    ap.add_argument("--box", type=v.bbox, help="סימון ידני x,y,w,h, בפיקסלים או בערכים 0-1")
    ap.add_argument("--box-at", type=v.secs, default=0.0, help="הזמן שבו הסימון הידני נכון")
    ap.add_argument("--effect", choices=["none", "blur", "pixelate", "spotlight", "outline"], default="outline", help="אפקט על האובייקט")
    ap.add_argument("--label", help="כיתוב שמרחף מעל האובייקט")
    ap.add_argument("--image", help="תמונה (PNG) שמוצמדת לאובייקט")
    ap.add_argument("--image-scale", type=v.positive, default=1.0, help="גודל התמונה ביחס לרוחב האובייקט")
    ap.add_argument("--anchor", choices=["above", "center", "below"], default="above", help="מיקום התמונה ביחס לאובייקט")
    ap.add_argument("--color", type=v.color, default="FF2D75", help="צבע המסגרת")
    ap.add_argument("--save-track", help="שמירת נתוני המעקב לקובץ JSON")
    ap.add_argument("--load-track", help="שימוש במעקב שנשמר קודם")
    return ap


def paint(f, b, kind, col):
    import cv2, numpy as np
    H, W = f.shape[:2]
    x0, y0 = max(0, int(b[0])), max(0, int(b[1]))
    x1, y1 = min(W, int(b[0] + b[2])), min(H, int(b[1] + b[3]))
    if kind == "none" or x1 - x0 < 4 or y1 - y0 < 4:
        return f
    o = f.copy()
    if kind == "outline":
        t, L = max(2, min(W, H) // 250), int(min(x1 - x0, y1 - y0) * .25)
        for px, py, sx, sy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
            cv2.line(o, (px, py), (px + sx * L, py), col, t, cv2.LINE_AA)
            cv2.line(o, (px, py), (px, py + sy * L), col, t, cv2.LINE_AA)
        return o
    r = f[y0:y1, x0:x1]
    if kind == "blur":
        o[y0:y1, x0:x1] = cv2.GaussianBlur(r, (0, 0), max(3, min(r.shape[:2]) / 6))
    elif kind == "pixelate":
        n = 10
        o[y0:y1, x0:x1] = cv2.resize(cv2.resize(r, (n, n), interpolation=cv2.INTER_AREA), r.shape[1::-1], interpolation=cv2.INTER_NEAREST)
    else:
        m = np.zeros((max(1, H // 4), max(1, W // 4)), np.float32)
        cv2.ellipse(m, ((x0 + x1) // 8, (y0 + y1) // 8), (max(1, (x1 - x0) // 6), max(1, (y1 - y0) // 6)), 0, 0, 360, 1, -1)
        m = cv2.resize(cv2.GaussianBlur(m, (0, 0), max(1, min(H, W) / 160)), (W, H))
        o = (f * (.25 + .75 * m[..., None])).astype(np.uint8)
    return o


def paste(f, im, cx, cy):
    """הדבקת BGRA עם חיתוך בגבולות הפריים"""
    import numpy as np
    H, W = f.shape[:2]
    h, w = im.shape[:2]
    x, y = int(cx - w / 2), int(cy - h / 2)
    a, b, c, d = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if a >= c or b >= d:
        return f
    o, p = f.copy(), im[b - y:d - y, a - x:c - x].astype(np.float32)
    al = p[..., 3:] / 255
    o[b:d, a:c] = (o[b:d, a:c] * (1 - al) + p[..., :3] * al).astype(np.uint8)
    return o


def main(a):
    cv2, np = v.need("cv2", "numpy")
    if sum(map(bool, (a.detect, a.box, a.load_track))) != 1:
        v.die("יש לבחור אחד: --detect (אוטומטי), --box (סימון ידני) או --load-track")
    if a.detect and a.detect != "face" and a.detect not in v.COCO:
        v.die(f"סוג לא מוכר: {a.detect}. האפשרויות: face, {', '.join(v.COCO)}")
    i = v.video_info(a.input)
    im = cv2.imread(a.image, cv2.IMREAD_UNCHANGED) if a.image and not a.dry_run else None
    if a.image and not a.dry_run:
        if im is None or im.ndim < 3:
            v.die(f"לא ניתן לקרוא את התמונה {a.image}")
        if im.shape[2] == 3:
            im = np.dstack([im, np.full(im.shape[:2], 255, np.uint8)])
    v.outpath(a, a.input)
    if a.dry_run:
        bx, seen = np.array([[i.w * .4, i.h * .4, i.w * .2, i.h * .2]] * 3), [True] * 3
    elif a.load_track:
        bx, seen = tracking.load(a.load_track, i)
    else:
        print("שלב 1 מתוך 2: מעקב", file=sys.stderr)
        bx, seen = tracking.follow(a.input, i, a.box, a.detect, start=a.box_at, dur=5 if a.preview else None)
    if a.save_track and not a.dry_run:
        tracking.save(a.save_track, i, bx, seen)
    # האפקט נעלם אם האובייקט לא נראה יותר מרבע שנייה
    g = max(1, round(i.fps / 4))
    vis = [any(seen[max(0, k - g):k + g + 1]) for k in range(len(seen))]
    vf = ""
    if a.label:
        px = round(min(i.w, i.h) * .05)
        ev = [v.ass_event(k / i.fps, (k + 1) / i.fps, "L", "{\\pos(%.1f,%.1f)}%s" % (b[0] + b[2] / 2, max(px * 1.3, b[1] - px * .3), v.ass_text(a.label)))
              for k, b in enumerate(bx) if vis[k]]
        p = v.tmpfile(".ass")
        p.write_text(v.ass_file(i.w, i.h, [v.ass_style("L", "Heebo Black", px, "FFFFFF", bw=px * .1, align=2, bold=False)], ev), "utf-8")
        vf = v.ass_filter(p)
    col = tuple(int(a.color[k:k + 2], 16) for k in (4, 2, 0))

    def fn(f, n, t):
        if n >= len(bx) or not vis[n]:
            return f
        b = bx[n]
        f = paint(f, b, a.effect, col)
        if im is not None:
            w = max(2, int(b[2] * a.image_scale))
            h = max(2, int(w * im.shape[0] / im.shape[1]))
            if w < 4 * i.w and h < 4 * i.h:
                cy = {"above": b[1] - h / 2, "center": b[1] + b[3] / 2, "below": b[1] + b[3] + h / 2}[a.anchor]
                f = paste(f, cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA), b[0] + b[2] / 2, cy)
        return f
    v.process(a, a.input, i, fn, vf=vf)


if __name__ == "__main__":
    main(build_parser().parse_args())
