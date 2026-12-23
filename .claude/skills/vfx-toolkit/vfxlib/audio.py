"""Audio: loading, loudness, synthesised effects and beat detection (NumPy/SciPy only)."""
from __future__ import annotations
import json, re, subprocess
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt, stft
from .core import SR, VfxError, probe, run


def load(path, start=0.0, duration=None):
    """(n, 2) float32 at 48 kHz; silence when the file has no audio track."""
    m = probe(path)
    if not m.has_audio:
        return np.zeros((int((duration or m.duration) * SR), 2), np.float32)
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{start}", "-i", m.path]
    if duration:
        cmd += ["-t", f"{duration}"]
    x = np.frombuffer(run(cmd + ["-vn", "-ac", "2", "-ar", SR, "-f", "f32le", "-"]).stdout, np.float32).reshape(-1, 2).copy()
    if duration:
        n = int(duration * SR)
        x = x[:n] if len(x) >= n else np.vstack([x, np.zeros((n - len(x), 2), np.float32)])
    return x


def write(path, x):
    wavfile.write(str(path), SR, (np.clip(x, -1, 1) * 32767).astype(np.int16))


def master(x, lufs=-14.0, peak=-1.0):
    """Two-pass EBU R128 normalisation through FFmpeg."""
    x = np.asarray(x, np.float32)
    if np.abs(x).max(initial=0) < 1e-4 or len(x) < SR // 2:
        return x
    raw = ["-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-"]
    base = f"loudnorm=I={lufs}:TP={peak}:LRA=11"
    r = subprocess.run(["ffmpeg", "-hide_banner", *raw, "-af", base + ":print_format=json", "-f", "null", "-"], input=x.tobytes(), capture_output=True)
    m = re.search(rb"\{[^{}]+\}\s*$", r.stderr.strip())
    if not m:
        raise VfxError("FFmpeg loudnorm did not return a measurement.")
    d = json.loads(m[0])
    if "inf" in d["input_i"]:
        return x
    af = f"{base}:measured_I={d['input_i']}:measured_TP={d['input_tp']}:measured_LRA={d['input_lra']}:measured_thresh={d['input_thresh']}:offset={d['target_offset']}:linear=true,aresample={SR}"
    r = subprocess.run(["ffmpeg", "-v", "error", *raw, "-af", af, "-f", "f32le", "-ar", str(SR), "-"], input=x.tobytes(), capture_output=True)
    if r.returncode:
        raise VfxError("Loudness normalisation failed: " + r.stderr.decode(errors="replace")[-400:])
    y = np.frombuffer(r.stdout, np.float32).reshape(-1, 2)
    return y[:len(x)] if len(y) >= len(x) else np.vstack([y, np.zeros((len(x) - len(y), 2), np.float32)])


def add(dst, x, t, gain=1.0):
    i = int(t * SR)
    if i < 0:
        x, i = x[-i:], 0
    n = min(len(x), len(dst) - i)
    if n > 0:
        dst[i:i + n] += x[:n] * gain
    return dst


def fade(x, a=0.01, b=0.02):
    x = x.copy()
    na, nb = min(len(x), int(a * SR)), min(len(x), int(b * SR))
    if na:
        x[:na] *= np.linspace(0, 1, na)[:, None]
    if nb:
        x[-nb:] *= np.linspace(1, 0, nb)[:, None]
    return x


# ------------------------------------------------------------ synthesis
def _band(n, lo, hi, g):
    return sosfilt(butter(2, [lo, hi], "band", fs=SR, output="sos"), g.standard_normal((n, 2)), axis=0)


def _osc(f):
    return np.sin(2 * np.pi * np.cumsum(f) / SR)[:, None] * np.ones(2)


def sfx(kind, dur=None, seed=1):
    """Returns (samples, lead) where lead is how long before the cue the sound must start."""
    g = np.random.default_rng(seed)
    default = dict(whoosh=.7, riser=2.0, impact=1.6, subdrop=1.8, shimmer=1.6, tick=.08, hum=3.0, reverse=1.2, glitch=.35, boom=2.4)
    if kind not in default:
        raise VfxError(f"Unknown sound '{kind}'. Available: {', '.join(default)}")
    d = dur or default[kind]
    n = int(d * SR)
    t = np.arange(n) / SR
    q = t / d
    T = t[:, None]
    lead = 0.0
    if kind == "whoosh":
        e = np.exp(-((q - .55) / .2) ** 2)
        a, b = _band(n, 250, 1400, g), _band(n, 1500, 7000, g)
        pan = np.stack([1 - q, q], 1) * .8 + .2
        x, lead = (a * .5 + b * .28 * q[:, None]) * e[:, None] * pan, d * .55
    elif kind == "riser":
        x = _band(n, 900, 9000, g) * .28 * (q ** 3)[:, None] + _osc(110 * 2 ** (q * 2.5)) * .12 * (q ** 2)[:, None]
        lead = d
    elif kind in ("impact", "boom"):
        k = 3.2 if kind == "impact" else 1.7
        x = _osc(42 + 95 * np.exp(-t * 20)) * .85 * np.exp(-T * k) + _band(n, 90, 2600, g) * .35 * np.exp(-T * 9)
    elif kind == "subdrop":
        x = _osc(36 + 120 * np.exp(-t * 2.8)) * .7 * np.exp(-T * 1.6)
    elif kind == "shimmer":
        x = _band(n, 4000, 12000, g) * .05 * np.sin(np.pi * q)[:, None]
        for _ in range(int(70 * d)):
            i = int(g.beta(1.6, 2.6) * n)
            m = min(n - i, int(.3 * SR))
            s = np.arange(m) / SR
            p = g.random()
            x[i:i + m] += (np.sin(2 * np.pi * g.uniform(2400, 8000) * s) * np.exp(-s * g.uniform(14, 40)) * .035)[:, None] * [1 - p, p]
    elif kind == "tick":
        x = _osc(np.full(n, 2100.)) * .3 * np.exp(-T * 90)
    elif kind == "hum":
        x = sum(_osc(np.full(n, f)) * a for f, a in ((55, .16), (82.5, .09), (110.4, .06), (220.7, .02))) * np.sin(np.pi * q)[:, None] ** .5
    elif kind == "reverse":
        y, _ = sfx("impact", d, seed)
        x, lead = y[::-1], d
    else:
        x = _band(n, 700, 6000, g) * .4 * (np.sin(2 * np.pi * 27 * t) > 0)[:, None] * np.exp(-T * 6)
    return fade(np.tanh(x).astype(np.float32), .003, .03), lead


# ------------------------------------------------------------ analysis
def onset_envelope(x, hop=512, sr=22050):
    """Log-band spectral flux. Returns (envelope, low-band envelope, frames per second)."""
    mono = x.mean(1)
    n = int(len(mono) * sr / SR)
    mono = sosfilt(butter(4, 10000, "low", fs=SR, output="sos"), mono)
    mono = np.interp(np.arange(n) * SR / sr, np.arange(len(mono)), mono)
    f, _, Z = stft(mono, sr, nperseg=2048, noverlap=2048 - hop, boundary="zeros", padded=True)
    edges = np.geomspace(40, 10000, 41)
    B = np.stack([np.abs(Z[(f >= a) & (f < max(b, a + 12))]).sum(0) for a, b in zip(edges[:-1], edges[1:])])
    L = np.log1p(200 * B / (B.max() + 1e-9))
    D = np.maximum(0, np.diff(L, axis=1, prepend=L[:, :1]))
    env, low = D.mean(0), D[:10].mean(0)
    k = int(sr / hop * .5) | 1
    env = np.maximum(0, env - np.convolve(env, np.ones(k) / k, "same"))
    return env / (env.std() + 1e-9), low / (low.std() + 1e-9), sr / hop


LAG = .013     # the onset envelope rises this long before the hit (measured on click tracks)


def beats(x, bpm=None):
    """Dynamic-programming beat tracker. Returns dict(bpm, beats, downbeats, confidence)."""
    env, low, fr = onset_envelope(x)
    if len(env) < fr * 3:
        raise VfxError("Music must be at least 3 seconds long for beat detection.")
    if bpm is None:
        e = env - env.mean()
        ac = np.correlate(e, e, "full")[len(e) - 1:]
        lags = np.arange(int(fr * 60 / 200), int(fr * 60 / 60) + 1)
        score = (ac[lags] + .5 * ac[np.minimum(lags * 2, len(ac) - 1)]) * np.exp(-.5 * (np.log2(60 * fr / lags / 120) / .9) ** 2)
        i = int(np.argmax(score))
        lag = float(lags[i])
        if 0 < i < len(lags) - 1:
            a, b, c = score[i - 1:i + 2]
            lag += .5 * (a - c) / (a - 2 * b + c + 1e-12)
        bpm = 60 * fr / lag
    P = 60 * fr / bpm
    w = np.exp(-.5 * (np.arange(-int(P), int(P) + 1) / (P / 32)) ** 2)
    loc = np.convolve(env, w, "same")
    cum, back = loc.copy(), np.full(len(loc), -1)
    r = np.arange(-int(2 * P), -int(P / 2) + 1)
    pen = -100 * np.log(-r / P) ** 2
    for i in range(int(2 * P), len(loc)):
        s = cum[i + r] + pen
        j = int(np.argmax(s))
        cum[i] += s[j]
        back[i] = i + r[j]
    i = len(cum) - 1 - int(P) + int(np.argmax(cum[-int(P) - 1:]))
    b = []
    while i >= 0:
        b.append(i)
        i = back[i]
    b = np.array(b[::-1])
    # confidence = how strongly the onsets repeat at the beat period (and its multiples) compared with other lags
    z = env - env.mean()
    zz = np.correlate(z, z, "full")[len(z) - 1:]
    zz = zz / (zz[0] + 1e-12) * len(z) / np.maximum(1, len(z) - np.arange(len(z)))
    near = lambda q: zz[max(1, int(q) - 2):int(q) + 4].max() if q < len(z) * .6 else None
    peaks = [v for v in (near(P * m) for m in (1, 2, 3, 4)) if v is not None]
    floor = np.percentile(np.abs(zz[int(P * .4):int(min(len(z) * .6, P * 4.5))]), 75)
    conf = float(np.clip((np.mean(peaks) - floor) / .35, 0, 1))
    if len(b) > 8:      # the tracked beats give a finer tempo than one autocorrelation lag
        bpm = 60 * fr / np.polyfit(np.arange(len(b)), b, 1)[0]
    phase = max(range(4), key=lambda p: np.mean([low[max(0, k - 2):k + 3].max() for k in b[p::4]] or [0]))
    return dict(bpm=round(float(bpm), 2), beats=(b / fr + LAG).round(4).tolist(), downbeats=(b[phase::4] / fr + LAG).round(4).tolist(), confidence=round(conf, 3))
