#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("תיקון צבע: איזון לבן, חשיפה וניגודיות, אוטומטי או ידני")
    ap.add_argument("--auto", type=v.unit, default=0.7, help="עוצמת התיקון האוטומטי 0-1. 0 מבטל")
    ap.add_argument("--exposure", type=float, default=0.0, help="חשיפה ידנית, בין -2 ל-2")
    ap.add_argument("--temperature", type=float, default=0.0, help="בין -1 (קר) ל-1 (חם)")
    ap.add_argument("--contrast", type=float, default=1.0, help="ניגודיות, 1 ללא שינוי")
    ap.add_argument("--saturation", type=float, default=1.0, help="רוויה, 1 ללא שינוי")
    ap.add_argument("--sharpen", type=v.unit, default=0.0, help="חידוד 0-1")
    return ap


def analyse(px, k):
    """px: פיקסלים BGR. תיקון אחיד לכל הסרטון, כדי שלא יהיו הבהובים"""
    import numpy as np
    lum = px.mean(1)
    lo, hi = np.percentile(lum, [.5, 99.5])
    lo, hi = min(lo, 50) * k, 255 - (255 - max(hi, 170)) * k
    mid = px[(lum > 30) & (lum < 225)]
    m = mid.mean(0) if len(mid) > 100 else np.full(3, 128.)
    gain = np.clip(1 + (m.mean() / np.maximum(m, 1) - 1) * k * .7, .8, 1.25)
    level = np.clip((np.median(lum) - lo) / max(1, hi - lo), .05, .95)
    gamma = float(np.clip(1 + (np.log(level) / np.log(.45) - 1) * k * .6, .75, 1.5))
    return lo / 255, hi / 255, [float(q) for q in gain[::-1]], gamma


def main(a):
    i = v.video_info(a.input)
    f = []
    if a.auto and not a.dry_run:
        import numpy as np
        n = 24
        w = max(2, round(160 * i.w / i.h / 2) * 2)
        px = np.concatenate([q.reshape(-1, 3) for q in v.frames(a.input, i, w, 160, fps=min(4, max(.05, n / max(i.dur, 1))))])
        lo, hi, g, gm = analyse(px.astype(np.float32), a.auto)
        f.append(f"colorlevels=rimin={lo:.4f}:gimin={lo:.4f}:bimin={lo:.4f}:rimax={hi:.4f}:gimax={hi:.4f}:bimax={hi:.4f}")
        f.append(f"colorchannelmixer=rr={g[0]:.4f}:gg={g[1]:.4f}:bb={g[2]:.4f}")
        f.append(f"eq=gamma={gm:.4f}")
        print(f"תיקון אוטומטי: שחור {lo:.2f}, לבן {hi:.2f}, איזון RGB {g[0]:.2f}/{g[1]:.2f}/{g[2]:.2f}, גמא {gm:.2f}", file=sys.stderr)
    if a.exposure:
        f.append(f"exposure=exposure={max(-2, min(2, a.exposure))}")
    if a.temperature:
        t = max(-1, min(1, a.temperature))
        f.append(f"colortemperature=temperature={6500 - 2200 * t if t > 0 else 6500 - 4500 * t:.0f}")
    if a.contrast != 1 or a.saturation != 1:
        f.append(f"eq=contrast={a.contrast}:saturation={a.saturation}")
    if a.sharpen:
        f.append(f"unsharp=5:5:{a.sharpen * 1.5:g}:5:5:0")
    v.ff(a, [a.input], v.head(0, i, fmt="gbrp") + "," + ",".join([*f, "format=yuv420p"]) + "[v]", amap="0:a?")


if __name__ == "__main__":
    main(build_parser().parse_args())
