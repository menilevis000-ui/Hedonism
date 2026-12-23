#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

LOOKS = {
    "teal-orange": "colorbalance=rs=-.12:gs=.02:bs=.14:rh=.12:gh=.02:bh=-.12,curves=all='0/0 .25/.21 .75/.8 1/1'",
    "warm": "colortemperature=temperature=5200:mix=.8,eq=saturation=1.08",
    "cold": "colortemperature=temperature=8500:mix=.8,eq=saturation=.95",
    "noir": "hue=s=0,curves=all='0/0 .3/.18 .7/.82 1/1'",
    "vintage": "curves=r='0/.08 .5/.54 1/.95':g='0/.05 .5/.5 1/.92':b='0/.14 .5/.46 1/.8',eq=saturation=.8",
    "neon-night": "colorbalance=rs=.08:gs=-.08:bs=.2:rm=.05:gm=-.06:bm=.1:rh=.05:bh=.08,eq=saturation=1.35:contrast=1.08",
    "matte": "curves=all='0/.09 .3/.32 1/.94',eq=saturation=.88",
    "vivid": "vibrance=intensity=.5,curves=all='0/0 .25/.22 .75/.79 1/1'",
    "bleach": "eq=saturation=.45:contrast=1.25,curves=all='0/0 .5/.5 1/1'",
    "golden": "colorbalance=rm=.1:gm=.03:bm=-.1:rh=.1:gh=.05:bh=-.1,eq=saturation=1.1:gamma=1.05",
}


def build_parser():
    ap = v.parser("עיצוב צבע (Color Grading) לפי מראה מוכן או קובץ LUT")
    ap.add_argument("--look", choices=list(LOOKS), default="teal-orange", help="המראה")
    ap.add_argument("--lut", help="קובץ LUT מסוג .cube במקום מראה מוכן")
    ap.add_argument("--intensity", type=v.unit, default=0.8, help="עוצמה 0-1")
    ap.add_argument("--ranges", type=v.ranges, help="טווחי זמן. ללא ערך: כל הסרטון")
    return ap


def main(a):
    i = v.video_info(a.input)
    if a.lut and not a.dry_run and not Path(a.lut).is_file():
        v.die(f"קובץ ה-LUT לא נמצא: {a.lut}")
    f = f"lut3d=file={v.esc(Path(a.lut).resolve())}:interp=tetrahedral" if a.lut else LOOKS[a.look]
    v.ff(a, [a.input], v.head(0, i, fmt="gbrp") + f",split[o][g];[g]{f},format=gbrp[c];[c][o]blend=all_mode=normal:all_opacity={a.intensity}"
         f"{v.enable(a.ranges)},format=yuv420p[v]", amap="0:a?")


if __name__ == "__main__":
    main(build_parser().parse_args())
