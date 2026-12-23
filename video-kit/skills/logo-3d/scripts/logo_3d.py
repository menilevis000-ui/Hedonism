#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser3d("הפיכת לוגו SVG או PNG שקוף ללוגו תלת-ממדי מסתובב")
    ap.add_argument("logo", help="קובץ הלוגו: SVG (מומלץ) או PNG עם רקע שקוף")
    ap.add_argument("--motion", choices=["spin", "flip", "zoom", "rise", "slam", "orbit"], default="spin", help="אנימציית הכניסה")
    ap.add_argument("--material", choices=["metal", "gold", "chrome", "plastic", "matte", "glass", "neon", "wire"], default="metal", help="חומר")
    ap.add_argument("--color", type=v.color, default="FFFFFF", help="צבע החומר (לא משפיע על gold ו-chrome)")
    ap.add_argument("--accent", type=v.color, default="FF2D75", help="צבע התאורה האחורית")
    ap.add_argument("--original-colors", action="store_true", help="שמירת צבעי ה-SVG המקוריים במקום חומר אחיד")
    ap.add_argument("--depth", type=v.positive, default=0.3, help="עובי הלוגו")
    ap.add_argument("--exit", action="store_true", help="אנימציית יציאה בסוף")
    return ap


def main(a):
    p = Path(a.logo)
    if not a.dry_run and not p.is_file():
        v.die(f"הלוגו לא נמצא: {p}")
    v.render3d(a, v.spec3d(a, kind="logo", svg=p.suffix.lower() == ".svg", original=a.original_colors, motion=a.motion, material=a.material,
                           color="#" + a.color, accent="#" + a.accent, depth=a.depth, exit=a.exit, files={"logo": str(p.resolve())}), back=a.over)


if __name__ == "__main__":
    main(build_parser().parse_args())
