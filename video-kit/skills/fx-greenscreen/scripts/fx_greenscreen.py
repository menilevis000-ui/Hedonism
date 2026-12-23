#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("הסרת מסך ירוק או כחול והחלפת הרקע")
    ap.add_argument("--bg", required=True, help="הרקע החדש: וידאו, תמונה, או צבע RRGGBB")
    ap.add_argument("--key", type=v.color, default="00B140", help="צבע המסך להסרה (ירוק 00B140, כחול 0047BB)")
    ap.add_argument("--similarity", type=v.unit, default=0.14, help="כמה גוונים קרובים להסיר 0-1")
    ap.add_argument("--blend", type=v.unit, default=0.06, help="רכות הקצוות 0-1")
    return ap


def main(a):
    i = v.video_info(a.input)
    kind = "blue" if int(a.key[4:], 16) > int(a.key[2:4], 16) else "green"
    g = (v.head(0, i, fmt="yuva444p") + f",chromakey=0x{a.key}:{max(.01, a.similarity)}:{a.blend},format=gbrap,"
         f"despill=type={kind}:mix=0.5:expand=0.1[fg];")
    inputs = [a.input]
    if v.is_image(a.bg):
        inputs.append(["-loop", "1", a.bg])
        g += f"[1:v]{v.fit(i.w, i.h)},fps={i.fps:g}[bg];"
    elif v.re.fullmatch(r"#?[0-9a-fA-F]{6}", a.bg) and not Path(a.bg).exists():
        g += f"color=0x{v.color(a.bg)}:s={i.w}x{i.h}:r={i.fps:g}[bg];"
    else:
        b = v.video_info(a.bg)
        inputs.append(["-stream_loop", "-1", a.bg])
        g += v.head(1, b, i.fps) + "," + v.fit(i.w, i.h) + "[bg];"
    v.ff(a, inputs, g + "[bg][fg]overlay=shortest=1:format=auto,format=yuv420p[v]", amap="0:a?", dur=i.dur or None)


if __name__ == "__main__":
    main(build_parser().parse_args())
