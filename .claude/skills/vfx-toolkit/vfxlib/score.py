"""Shot analysis: measurable picture and sound qualities, no guessing about meaning."""
import hashlib, json, subprocess
import cv2
import numpy as np
from . import audio
from .core import SR, FrameSource, VfxError, probe

WEIGHTS = {  # sharp, exposure, motion, steady, colour, loud, onset
    "balanced": (1.2, 1.0, .8, .8, .7, .5, .3),
    "concert": (.8, .6, 1.1, .4, 1.1, 1.0, .9),
    "corporate": (1.5, 1.4, .4, 1.4, .5, .3, .1),
    "detail": (1.8, 1.0, .2, 1.4, .9, .0, .0),
}
FPS = 6.0


def analyze(path, cache):
    m = probe(path)
    f = cache / ("score-" + hashlib.sha256(json.dumps([str(m.path.resolve()), m.path.stat().st_mtime_ns, "v2"]).encode()).hexdigest()[:16] + ".npz")
    if f.exists():
        return {k: v for k, v in np.load(f).items()}
    if m.is_image or not m.has_video:
        raise VfxError(f"{m.path.name} is not a video.")
    w = 256
    h = max(16, int(w * m.height / m.width))
    s = FrameSource(m, w, h, FPS)
    r = {k: [] for k in ("sharp", "expo", "motion", "shake", "colour", "cut")}
    prev = ph = None
    pv = np.zeros(2)
    for i in range(s.n):
        a = s.get(i)
        g = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY)
        r["sharp"].append(np.log1p(np.percentile(np.abs(cv2.Laplacian(g, cv2.CV_32F)), 97)))
        r["expo"].append(1 - min(1, ((g < 6).mean() * .6 + (g > 250).mean() * 2.2)) - abs(g.mean() - 105) / 260)
        hsv = cv2.cvtColor(a, cv2.COLOR_BGR2HSV)
        r["colour"].append(float((hsv[..., 1] / 255. * hsv[..., 2] / 255.).mean()))
        hh = cv2.calcHist([hsv], [0, 1, 2], None, [12, 6, 6], [0, 180, 0, 256, 0, 256]).ravel()
        hh /= hh.sum()
        if prev is None:
            mv, sh, ct = 0., 0., 1.
        else:
            fl = cv2.calcOpticalFlowFarneback(prev, g, None, .5, 3, 21, 2, 5, 1.1, 0)
            med = np.median(fl.reshape(-1, 2), 0)
            mv = float(np.abs(fl - med).mean() + .35 * np.hypot(*med))
            sh = float(np.hypot(*(med - pv)))
            pv = med
            ct = float(np.abs(hh - ph).sum() / 2)
        r["motion"].append(mv)
        r["shake"].append(sh)
        r["cut"].append(ct)
        prev, ph = g, hh
    s.close()
    n = len(r["sharp"])
    x = audio.load(path)
    k = int(SR / FPS)
    e = np.array([np.sqrt((x[j * k:(j + 1) * k] ** 2).mean() + 1e-12) if len(x[j * k:(j + 1) * k]) else 1e-6 for j in range(n)])
    r["loud"] = np.log10(e + 1e-4)
    if len(x) > SR and m.has_audio:
        env, _, fr = audio.onset_envelope(x)
        r["onset"] = np.interp(np.arange(n) / FPS, np.arange(len(env)) / fr, np.maximum.accumulate(env * 0) + env)
    else:
        r["onset"] = np.zeros(n)
    c = np.array(r["cut"])
    med = np.median(c[1:]) if n > 2 else 0
    r["is_cut"] = (c > np.maximum(.35, med * 4)).astype(np.float32)
    r["is_cut"][0] = 0
    out = {k: np.asarray(v, np.float32) for k, v in r.items()}
    out["duration"] = np.float32(m.duration)
    np.savez(f, **out)
    return out


def score(feats, mode):
    """Per-sample score for each clip, normalised across all clips so they compete fairly."""
    W = WEIGHTS[mode]
    allv = {k: np.concatenate([f[k] for f in feats]) for k in ("sharp", "expo", "motion", "shake", "colour", "loud", "onset")}
    rng = {k: (np.percentile(v, 5), np.percentile(v, 95)) for k, v in allv.items()}

    def nz(f, k):
        a, b = rng[k]
        return np.clip((f[k] - a) / (b - a), 0, 1) if b - a > 1e-5 else np.full(len(f[k]), .5)
    out = []
    for f in feats:
        parts = np.stack([nz(f, "sharp"), nz(f, "expo"), nz(f, "motion"), 1 - nz(f, "shake"), nz(f, "colour"), nz(f, "loud"), nz(f, "onset")])
        out.append((np.tensordot(W, parts, 1) / sum(W), parts))
    return out


def best_windows(feats, mode, length, count, gap=.5, per_clip=None):
    """Top non-overlapping windows that do not cross a cut. Returns dicts sorted by score."""
    sc = score(feats, mode)
    cand = []
    k = max(1, int(round(length * FPS)))
    for c, (f, (s, parts)) in enumerate(zip(feats, sc)):
        for i in range(0, max(1, len(s) - k + 1)):
            if f["is_cut"][i + 1:i + k].any() or i / FPS + length > f["duration"] + .02:
                continue
            j = slice(i, i + k)
            cand.append((float(s[j].mean() * .75 + s[j].min() * .25), c, i / FPS, parts[:, j].mean(1)))
    cand.sort(key=lambda z: -z[0])
    names = ("sharp", "exposure", "motion", "steady", "colour", "loud", "onset")
    out = []
    for v, c, t, p in cand:
        if any(o["clip"] == c and abs(o["start"] - t) < length + gap for o in out) or (per_clip and sum(o["clip"] == c for o in out) >= per_clip):
            continue
        out.append(dict(clip=c, start=round(t, 3), duration=length, score=round(v, 3), why={n: round(float(x), 2) for n, x in zip(names, p)}))
        if len(out) >= count:
            break
    return out
