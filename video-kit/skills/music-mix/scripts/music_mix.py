#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("הוספת מוזיקת רקע, עם הנמכה אוטומטית בזמן דיבור", video=False)
    ap.add_argument("--music", required=True, help="קובץ המוזיקה")
    ap.add_argument("--volume", type=v.unit, default=0.35, help="עוצמת המוזיקה 0-1")
    ap.add_argument("--voice", type=float, default=1.0, help="עוצמת השמע המקורי. 0 משתיק")
    ap.add_argument("--no-duck", action="store_true", help="ביטול ההנמכה האוטומטית בזמן דיבור")
    ap.add_argument("--music-start", type=v.secs, default=0.0, help="מאיזה רגע בשיר להתחיל")
    ap.add_argument("--fade", type=float, default=1.5, help="משך הכניסה והיציאה של המוזיקה בשניות")
    return ap


def main(a):
    i = v.video_info(a.input)
    f = min(max(a.fade, .01), i.dur / 3)
    g = (f"[1:a]aresample=48000,aformat=channel_layouts=stereo,volume={a.volume},atrim=0:{i.dur:.3f},"
         f"afade=t=in:d={f:g},afade=t=out:st={i.dur - f:.3f}:d={f:g}[m]")
    if i.audio and a.voice > 0:
        g += f";[0:a]aresample=48000,aformat=channel_layouts=stereo,volume={a.voice}"
        if a.no_duck:
            g += "[o];[m][o]"
        else:
            g += ",asplit[o][k];[m][k]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[d];[d][o]"
        g += "amix=inputs=2:normalize=0:duration=longest,"
    else:
        g += ";[m]"
    g += "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]"
    v.ff(a, [a.input, ["-stream_loop", "-1", "-ss", f"{a.music_start:.3f}", a.music]], g, vmap="0:v:0", amap="[a]", dur=i.dur,
         enc=["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"])


if __name__ == "__main__":
    main(build_parser().parse_args())
