#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser3d("כיתוב תלת-ממדי מונפש בעברית ובאנגלית")
    ap.add_argument("--text", required=True, help="הטקסט. \\n לשורה חדשה")
    ap.add_argument("--motion", choices=["spin", "flip", "zoom", "rise", "slam", "orbit", "letters"], default="letters", help="אנימציית הכניסה")
    ap.add_argument("--material", choices=["metal", "gold", "chrome", "plastic", "matte", "glass", "neon", "wire"], default="gold", help="חומר")
    ap.add_argument("--color", type=v.color, default="FFFFFF", help="צבע החומר (לא משפיע על gold ו-chrome)")
    ap.add_argument("--accent", type=v.color, default="FF2D75", help="צבע התאורה האחורית")
    ap.add_argument("--depth", type=v.positive, default=0.3, help="עובי האותיות")
    ap.add_argument("--font", help="קובץ גופן TTF. ברירת מחדל: Heebo Black")
    ap.add_argument("--exit", action="store_true", help="אנימציית יציאה בסוף")
    return ap


def main(a):
    if a.font and not Path(a.font).is_file():
        v.die(f"הגופן לא נמצא: {a.font}")
    v.render3d(a, v.spec3d(a, kind="text", text=a.text.replace("\\n", "\n"), motion=a.motion, material=a.material, color="#" + a.color,
                           accent="#" + a.accent, depth=a.depth, exit=a.exit, files={"font": str(Path(a.font).resolve())} if a.font else {}), back=a.over)


if __name__ == "__main__":
    main(build_parser().parse_args())
