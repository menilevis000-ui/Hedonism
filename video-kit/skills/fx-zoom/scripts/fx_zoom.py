#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("זום: התקרבות איטית, התרחקות, או פאנץ' ברגעים מסוימים")
    ap.add_argument("--mode", choices=["in", "out", "punch", "pulse"], default="in",
                    help="in/out: תנועה איטית. punch: קפיצה פנימה ונשארים. pulse: קפיצה וחזרה")
    ap.add_argument("--amount", type=v.positive, default=1.2, help="עוצמת הזום, למשל 1.2 = 20%% קרוב יותר")
    ap.add_argument("--at", type=v.times, default="1", help="זמני הקפיצות עבור punch ו-pulse")
    ap.add_argument("--hold", type=v.positive, default=1.5, help="כמה זמן נשארים קרוב ב-punch")
    ap.add_argument("--focus", default="0.5,0.5", help="נקודת המיקוד x,y בין 0 ל-1 (0,0 = שמאל למעלה)")
    return ap


def main(a):
    i = v.video_info(a.input)
    if not 1 < a.amount <= 5:
        v.die("--amount חייב להיות בין 1 ל-5")
    try:
        fx, fy = (min(1, max(0, float(q))) for q in a.focus.split(","))
    except ValueError:
        v.die("--focus בפורמט 0.5,0.4")
    k = a.amount - 1
    d = max(.1, min(5, i.dur) if a.preview else i.dur)
    if a.mode in ("in", "out"):
        p = f"min(T/{d:.3f},1)"
        e = f"({p}*{p}*(3-2*{p}))"
        z = f"(1+{k:g}*{e if a.mode == 'in' else f'(1-{e})'})"
    elif a.mode == "punch":
        e = "+".join(f"clip((T-{t:.3f})/0.12,0,1)*clip(({t + a.hold:.3f}-T)/0.12,0,1)" for t in a.at)
        z = f"(1+{k:g}*min(1,{e}))"
    else:
        z = f"(1+{k:g}*min(1,{v.pulse(a.at, .4)}))"
    # מרכז המבט זז אל נקודת המיקוד בלי לחרוג מגבולות התמונה
    x, y = f"({fx - .5:g})*(1-1/{z})", f"({fy - .5:g})*(1-1/{z})"
    v.ff(a, [a.input], v.head(0, i) + "," + v.camera(i, z, x, y) + "[v]", amap="0:a?")


if __name__ == "__main__":
    main(build_parser().parse_args())
