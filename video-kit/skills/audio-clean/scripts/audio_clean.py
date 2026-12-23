#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("ניקוי שמע: הפחתת רעש רקע, הבהרת דיבור ואיזון עוצמה", video=False)
    ap.add_argument("--noise", type=v.unit, default=0.5, help="עוצמת הפחתת הרעש 0-1")
    ap.add_argument("--voice", action="store_true", help="הדגשת דיבור וריכוך צלילי ס/ש")
    ap.add_argument("--loudness", type=float, default=-14, help="עוצמת יעד ב-LUFS (רשתות חברתיות: -14)")
    return ap


def main(a):
    i = v.video_info(a.input)
    if not i.audio:
        v.die("אין שמע בסרטון")
    if not -40 <= a.loudness <= -5:
        v.die("--loudness בין -40 ל--5")
    f = ["aresample=48000", "highpass=f=75"]
    if a.noise:
        f.append(f"afftdn=nr={6 + 24 * a.noise:.0f}:nf=-40:tn=1")
    if a.voice:
        f += ["equalizer=f=250:t=q:w=1:g=-2", "equalizer=f=3200:t=q:w=1.2:g=3", "deesser=i=0.4", "acompressor=threshold=0.1:ratio=3:attack=10:release=150"]
    f += [f"loudnorm=I={a.loudness}:TP=-1.5:LRA=11", "aresample=48000"]
    v.ff(a, [a.input], "[0:a]" + ",".join(f) + "[a]", vmap="0:v:0", amap="[a]",
         enc=["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"])


if __name__ == "__main__":
    main(build_parser().parse_args())
