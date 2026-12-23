#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v


def build_parser():
    ap = v.parser("ייצוב סרטון: תיקון רעידות יד, או תנועה חלקה לגמרי כמו על מסילה")
    ap.add_argument("--mode", choices=["standard", "smooth"], default="standard",
                    help="standard: תיקון רעידות יד. smooth: חלק לגמרי, מבטל גם נדנוד הליכה איטי והטיה")
    ap.add_argument("--strength", type=v.unit, default=0.5, help="עוצמת הייצוב 0-1 (במצב standard)")
    ap.add_argument("--zoom", type=float, default=0.0, help="זום נוסף באחוזים להסתרת שוליים (במצב standard)")
    ap.add_argument("--max-crop", type=v.unit, default=0.12, help="כמה מותר להתקרב כדי ליישר את התנועה (במצב smooth). 0.12 = 12%%")
    return ap


def smooth(a, i):
    if a.dry_run:
        return v.process(a, a.input, i, None)
    cv2, _ = v.need("cv2", "numpy")
    import rail
    k = min(1, 1280 / max(i.w, i.h))  # המדידה ברזולוציה מוגבלת, העיבוד במלאה
    w, h = round(i.w * k / 2) * 2, round(i.h * k / 2) * 2

    def gray():
        for f in v.frames(a.input, i, w, h, dur=5 if a.preview else None):
            yield cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
    log = lambda s: print(s, file=sys.stderr, flush=True)
    log("מודד את תנועת המצלמה")
    mats, z, level, b, q = rail.solve(gray, w, h, i.fps, a.max_crop, log=log)
    sx, sy = i.w / w, i.h / h
    for m in mats:  # מעבר מרזולוציית המדידה למלאה
        m[0, 1] *= sx / sy; m[1, 0] *= sy / sx; m[0, 2] *= sx; m[1, 2] *= sy
    v.process(a, a.input, i, lambda f, n, t: cv2.warpAffine(f, mats[min(n, len(mats) - 1)], (i.w, i.h), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE))
    print(f"נדנוד לרוחב: {b[0] / k:.2f} -> {q[0] / k:.2f} פיקסלים. לגובה: {b[1] / k:.2f} -> {q[1] / k:.2f}. "
          f"התקרבות: {(z - 1) * 100:.1f}%. מסלול: {'קו אחד חלק' if level == 'line' else f'החלקה של {level} שניות'}")


def main(a):
    i = v.video_info(a.input)
    v.outpath(a, a.input)
    if a.mode == "smooth":
        return smooth(a, i)
    p = v.tmpfile(".trf")
    n = v.head(0, i)
    print("שלב 1 מתוך 2: ניתוח תנועה", file=sys.stderr)
    v.execute(["ffmpeg", "-loglevel", "error", "-nostdin", "-y", "-i", a.input, "-filter_complex",
               n + f",vidstabdetect=shakiness={max(1, round(a.strength * 10))}:accuracy=15:result={v.esc(p)}[v]", "-map", "[v]", "-f", "null", "-"], a.dry_run)
    if a.dry_run:
        return
    v.ff(a, [a.input], n + f",vidstabtransform=input={v.esc(p)}:smoothing={round(10 + a.strength * 40)}:optzoom=1:zoom={a.zoom}:interpol=bicubic,unsharp=5:5:0.4[v]", amap="0:a?")


if __name__ == "__main__":
    main(build_parser().parse_args())
