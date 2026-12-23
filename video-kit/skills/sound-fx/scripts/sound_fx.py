#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

KINDS = ["whoosh", "impact", "riser", "drop", "click", "glitch", "ding", "heartbeat"]
SR = 48000


def items(s):
    out = []
    for p in s.split(","):
        k, _, t = p.strip().partition("@")
        if k not in KINDS or not t:
            raise v.argparse.ArgumentTypeError(f"פורמט: whoosh@1.5,impact@3. הסוגים: {', '.join(KINDS)}")
        out.append((k, v.secs(t)))
    return out


def build_parser():
    ap = v.parser("הוספת אפקטי סאונד מקוריים ברגעים מסוימים", video=False)
    ap.add_argument("--add", type=items, required=True, help="אפקט@זמן, מופרדים בפסיק: whoosh@1.5,impact@3. הסוגים: " + ", ".join(KINDS))
    ap.add_argument("--volume", type=v.unit, default=0.6, help="עוצמת האפקטים 0-1")
    return ap


def synth(kind):
    """סינתזה מקורית, ללא קבצים מוגנים. מחזיר (גל, רגע השיא בשניות)"""
    import numpy as np
    r = np.random.default_rng(3)
    T = lambda d: np.arange(int(SR * d)) / SR

    def band(n, lo, hi):
        F = np.fft.rfft(r.normal(size=n))
        q = np.fft.rfftfreq(n, 1 / SR)
        F *= np.exp(-.5 * (np.log2(np.maximum(q, 1) / np.sqrt(lo * hi)) / (np.log2(hi / lo) / 2)) ** 2)
        x = np.fft.irfft(F, n)
        return x / np.abs(x).max()
    peak = 0.0
    if kind == "whoosh":
        t, peak = T(.7), .35
        u = t / .7
        x = (band(len(t), 200, 900) * (1 - u) + band(len(t), 900, 5000) * u) * np.sin(np.pi * u) ** 2.5
    elif kind == "impact":
        t = T(1.4)
        x = np.sin(2 * np.pi * (42 * t + 60 * (1 - np.exp(-t * 18)) / 18)) * np.exp(-t * 4) + band(len(t), 300, 5000) * np.exp(-t * 28) * .6
    elif kind == "riser":
        t, peak = T(2), 2.0
        u = t / 2
        x = (np.sin(2 * np.pi * (180 * t + 160 * t ** 3)) * .4 + band(len(t), 1500, 9000) * .7) * u ** 2.2
    elif kind == "drop":
        t = T(1.6)
        x = np.sin(2 * np.pi * (32 * t + 110 * (1 - np.exp(-t * 3)) / 3)) * np.exp(-t * 1.8)
    elif kind == "click":
        t = T(.06)
        x = np.sin(2 * np.pi * 2100 * t) * np.exp(-t * 130) + band(len(t), 2000, 9000) * np.exp(-t * 260) * .5
    elif kind == "glitch":
        t = T(.35)
        x = np.sign(np.sin(2 * np.pi * np.repeat(r.uniform(150, 3500, 24), len(t) // 24 + 1)[:len(t)] * t)) * np.repeat(r.random(24) > .35, len(t) // 24 + 1)[:len(t)] * .5
    elif kind == "ding":
        t = T(1.6)
        x = sum(np.sin(2 * np.pi * f * t) * np.exp(-t * d) * q for f, d, q in ((1318, 3, 1), (2637, 5, .45), (3951, 8, .25)))
    else:
        t = T(.8)
        x = sum(np.where(t >= o, np.sin(2 * np.pi * 52 * (t - o)) * np.exp(-(t - o) * 16) * q, 0) for o, q in ((0, 1), (.26, .7)))
    e = min(len(x) // 4, 240)
    x[:e] *= np.linspace(0, 1, e) if kind not in ("impact", "click") else 1
    x[-e:] *= np.linspace(1, 0, e)
    return x / np.abs(x).max(), peak


def track(adds, dur, vol):
    import numpy as np
    out = np.zeros(int(SR * dur) + 1)
    for k, t in adds:
        x, p = synth(k)
        s = int((t - p) * SR)  # שיא האפקט נופל בדיוק על הזמן המבוקש
        if s < 0:
            x, s = x[-s:], 0
        n = min(len(x), len(out) - s)
        if n > 0:
            out[s:s + n] += x[:n] * vol
    return np.tanh(out)


def main(a):
    i = v.video_info(a.input)
    late = [t for _, t in a.add if t > i.dur]
    if late:
        v.die(f"הזמנים {late} אחרי סוף הסרטון ({i.dur:.1f} שניות)")
    p = v.tmpfile(".wav")
    if not a.dry_run:
        v.write_wav(p, track(a.add, i.dur, a.volume), SR)
    g = ("[0:a]aresample=48000,aformat=channel_layouts=stereo[o];[o][1:a]amix=inputs=2:normalize=0:duration=longest," if i.audio else "[1:a]") + "alimiter=limit=0.95[a]"
    v.ff(a, [a.input, p], g, vmap="0:v:0", amap="[a]", dur=i.dur, enc=["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"])


if __name__ == "__main__":
    main(build_parser().parse_args())
