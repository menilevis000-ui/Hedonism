#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("זיהוי חילופי סצנות ופיצול הסרטון לקליפים נפרדים")
    ap.add_argument("--sensitivity", type=v.unit, default=0.5, help="רגישות 0-1. גבוה = יותר חיתוכים")
    ap.add_argument("--min-length", type=v.positive, default=1.0, help="אורך סצנה מינימלי בשניות")
    ap.add_argument("--list-only", action="store_true", help="הצגת זמני הסצנות בלי ליצור קבצים")
    return ap


def cuts(diff, fps, sens, least):
    """חיתוך = קפיצה שבולטת גם ביחס לסביבה שלה, כדי שתנועה מהירה לא תיחשב סצנה"""
    import numpy as np
    d, out = np.asarray(diff, float), [0]
    th = .5 - .4 * sens
    for k in range(1, len(d)):
        near = np.concatenate([d[max(0, k - 6):k], d[k + 1:k + 7]])
        if d[k] > th and d[k] > 2.5 * (near.mean() if len(near) else 0) and (k - out[-1]) / fps >= least:
            out.append(k)
    return [k / fps for k in out]


def main(a):
    import numpy as np
    i = v.video_info(a.input)
    if a.dry_run:
        c = [0, 3]
    else:
        w, prev, diff = max(2, round(96 * i.w / i.h / 2) * 2), None, []
        for f in v.frames(a.input, i, w, 96):
            q = (f >> 5).astype(int)
            h = np.bincount((q[..., 0] * 64 + q[..., 1] * 8 + q[..., 2]).ravel(), minlength=512) / (w * 96)
            diff.append(0 if prev is None else np.abs(h - prev).sum() / 2)
            prev = h
        c = cuts(diff, i.fps, a.sensitivity, a.min_length)
    seg = [(s, e) for s, e in zip(c, [*c[1:], i.dur]) if e - s > .05]
    for k, (s, e) in enumerate(seg, 1):
        print(f"סצנה {k}: {s:.2f} - {e:.2f}")
    if a.list_only:
        return
    base = Path(a.output) if a.output else Path(a.input).with_name(f"{Path(a.input).stem}_scenes.mp4")
    if not base.suffix:
        base = base / f"{Path(a.input).stem}.mp4"
    for k, (s, e) in enumerate(seg, 1):
        a.output = str(base.with_name(f"{base.stem}_{k:03d}{base.suffix}"))
        v.ff(a, [["-ss", f"{s:.3f}", "-t", f"{e - s:.3f}", a.input]], v.head(0, i) + "[v]", src=a.input, amap="0:a?")


if __name__ == "__main__":
    main(build_parser().parse_args())
