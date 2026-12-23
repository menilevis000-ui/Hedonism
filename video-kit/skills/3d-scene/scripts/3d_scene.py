#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser3d("אנימציית תלת-ממד של צורות: אובייקט מסתובב, ריחוף, פיצוץ, מנהרה", 6.0)
    ap.add_argument("--shape", choices=["cube", "sphere", "torus", "knot", "diamond", "ring", "pyramid"], default="knot", help="הצורה")
    ap.add_argument("--motion", choices=["float", "orbit", "rain", "explode", "tunnel"], default="float", help="סוג התנועה")
    ap.add_argument("--count", type=int, default=1, help="מספר הצורות (1-300)")
    ap.add_argument("--material", choices=["metal", "gold", "chrome", "plastic", "matte", "glass", "neon", "wire"], default="chrome", help="חומר")
    ap.add_argument("--color", type=v.color, default="8B5CF6", help="צבע החומר (לא משפיע על gold ו-chrome)")
    ap.add_argument("--accent", type=v.color, default="FF2D75", help="צבע התאורה האחורית")
    ap.add_argument("--speed", type=v.positive, default=1.0, help="מהירות יחסית")
    return ap


def main(a):
    if not 1 <= a.count <= 300:
        v.die("--count בין 1 ל-300")
    v.render3d(a, v.spec3d(a, kind="objects", shape=a.shape, motion=a.motion, count=a.count, material=a.material,
                           color="#" + a.color, accent="#" + a.accent, speed=a.speed), back=a.over)


if __name__ == "__main__":
    main(build_parser().parse_args())
