#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser3d("הצגת וידאו או תמונה על כרטיס תלת-ממדי מרחף", 6.0)
    ap.add_argument("input", help="הווידאו או התמונה שיופיעו על הכרטיס")
    ap.add_argument("--motion", choices=["float", "spin", "tilt", "push"], default="float", help="תנועת הכרטיס")
    ap.add_argument("--color", type=v.color, default="202028", help="צבע המסגרת")
    ap.add_argument("--accent", type=v.color, default="FF2D75", help="צבע התאורה האחורית")
    ap.add_argument("--exit", action="store_true", help="אנימציית יציאה בסוף")
    return ap


def main(a):
    import shutil, subprocess, tempfile
    i = v.video_info(a.input)
    d = min(a.duration, 5) if a.preview else a.duration
    if not v.is_image(a.input) and i.dur:
        d = min(d, i.dur)
    a.duration = d
    spec = v.spec3d(a, kind="card", motion=a.motion, color="#" + a.color, accent="#" + a.accent, aspect=i.w / i.h, exit=a.exit, frameCount=1, files={})
    if a.dry_run:
        return v.render3d(a, spec, src=a.input, back=a.over)
    v.outpath(a, a.input)  # בדיקת הפלט לפני חילוץ הפריימים
    tmp = Path(tempfile.mkdtemp(prefix="vkit-card-"))
    try:
        s = min(1, 1280 / max(i.w, i.h))
        vf = v.head(0, i, a.fps, "yuvj420p").replace("[0:v]", "") + f",scale={int(i.w * s) // 2 * 2}:{int(i.h * s) // 2 * 2}"
        v.execute(["ffmpeg", "-loglevel", "error", "-nostdin", "-i", a.input, "-t", f"{d:.3f}", "-vf", vf, "-q:v", "3",
                   *(["-frames:v", "1"] if v.is_image(a.input) else []), tmp / "%06d.jpg"])
        fr = sorted(tmp.glob("*.jpg"))
        spec["frameCount"], spec["files"] = len(fr), {f"f{k}": str(p) for k, p in enumerate(fr)}
        v.render3d(a, spec, src=a.input, back=a.over)
        if not a.over and not spec["transparent"] and i.audio:
            print("הערה: לפלט אין שמע. ניתן להוסיף מוזיקה עם /music-mix")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main(build_parser().parse_args())
