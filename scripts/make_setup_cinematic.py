"""Cinematic cut of the setup footage: speed ramps, motion-matched transitions, warm grade.

Run: python3 scripts/make_setup_cinematic.py <folder with 0437.mp4, ...> [edl.json]   (needs ffmpeg, numpy, opencv)
Default EDL: scripts/setup_cinematic_edl.json. The fast reel uses scripts/setup_reel_edl.json, where every
shot lasts "beats" x beatFrames, "crop" is [centre x, centre y, zoom], and "a"/"z" are its entry/exit effects.
Edit scripts/setup_cinematic_edl.json: "speed" is a list of [source second, playback speed]
points, eased between each other; "into" is the transition from the previous shot
[type, frames, direction]. Fast parts get motion blur, slow parts are flow-interpolated.
"""
import json, os, subprocess, sys, tempfile
from multiprocessing import Pool
import cv2
import numpy as np

SRC = sys.argv[1]
E = json.load(open(sys.argv[2] if len(sys.argv) > 2 else "scripts/setup_cinematic_edl.json"))
OUT = E["out"]
SHOTS, FPS = E["shots"], E["fps"]
for s in SHOTS: s.setdefault("into", ["cut", 0])
w, h, SF, W, H, SR = 720, 1280, 50, 1080, 1920, 48000

mix = lambda r, g, b: f"format=gbrp,colorchannelmixer=rr={r}:gg={g}:bb={b}"
GRADE = {
    "neutral": mix(1.03, 1.0, 0.96) + ",eq=gamma=1.15:saturation=0.98",
    "soft": mix(1.03, 1.0, 0.97) + ",eq=gamma=1.36:saturation=1.0",
    "dark": mix(1.0, 0.99, 1.04) + ",eq=gamma=1.34:saturation=0.95",
    "yellow": mix(1.0, 0.95, 1.14) + ",eq=gamma=1.20:saturation=0.88",
    "glow": mix(1.03, 1.0, 0.98) + ",eq=gamma=1.08:saturation=1.10",
    "blue": mix(1.06, 0.99, 0.97) + ",eq=gamma=1.34:saturation=1.02",
}


def curve(s):
    """Source position (seconds) for every output frame boundary."""
    t, v = np.array(s["speed"], float).T
    ts = np.arange(t[0], t[-1], 0.0005)
    i = np.clip(np.searchsorted(t, ts, "right") - 1, 0, len(t) - 2)
    u = (ts - t[i]) / (t[i + 1] - t[i])
    u = u * u * (3 - 2 * u)
    sp = np.exp(np.log(v[i]) * (1 - u) + np.log(v[i + 1]) * u)
    out = np.concatenate([[0], np.cumsum(0.0005 / sp)[:-1]])
    if "beats" in s:  # keep the ramp's shape, fit it exactly to the beat grid
        n = s["beats"] * E["beatFrames"]; out *= n / FPS / out[-1]
    else: n = int(out[-1] * FPS)
    return out, ts, np.interp(np.arange(n + 1) / FPS, out, ts)


def retime(job):
    i, tmp = job; cv2.setNumThreads(1)
    s = SHOTS[i]; out, ts, pos = curve(s); a = pos[0]
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(a), "-t", str(ts[-1] - a + 0.1), "-i", f"{SRC}/{s['clip']}.mp4",
                          "-an", "-vf", GRADE[s["grade"]] + ",format=bgr24", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3); last = len(fr) - 1
    p = np.minimum((pos - a) * SF, last); n = len(p) - 1
    dst = np.lib.format.open_memmap(f"{tmp}/{i}.npy", "w+", np.uint8, (n, h, w, 3))
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32)); cache = {}
    small = lambda k: cv2.cvtColor(cv2.resize(fr[k], (w // 2, h // 2), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    for k in range(n):
        step = p[k + 1] - p[k]
        if step > 2.6:  # fast: shutter blur over the real frames in between
            lo, hi = int(p[k]), min(last + 1, int(p[k] + step * (E.get("shutter", 0.7) if step > 6 else 0.5)) + 1)
            dst[k] = fr[lo:hi].mean(0, dtype=np.float32).round()
            continue
        lo = int(p[k]); f = float(p[k] - lo)
        if f < 0.12 or lo >= last: dst[k] = fr[lo]; continue
        if f > 0.88: dst[k] = fr[lo + 1]; continue
        if lo not in cache:
            up = lambda F: cv2.resize(F, (w, h)) * 2
            A, Bb = small(lo), small(lo + 1)
            cache = {lo: (up(dis.calc(A, Bb, None)), up(dis.calc(Bb, A, None)))}
        F, G = cache[lo]
        x = cv2.remap(fr[lo], gx - f * F[..., 0], gy - f * F[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        y = cv2.remap(fr[lo + 1], gx - (1 - f) * G[..., 0], gy - (1 - f) * G[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        dst[k] = cv2.addWeighted(x, 1 - f, y, f, 0)
    dst.flush()
    return n


ease = lambda p: p * p * p * (p * (6 * p - 15) + 10)


def zoomed(img, z, blur):
    if blur > 0.03:  # heavy blur: many samples at half size, so no dotted steps
        ks, d = int(np.clip(blur * 130, 10, 44)), 2
        img = cv2.resize(img, (W // d, H // d), interpolation=cv2.INTER_AREA)
    else: ks, d = 1, 1
    acc = np.zeros((H // d, W // d, 3), np.float32)
    for j in range(ks):
        m = cv2.getRotationMatrix2D((W / 2 / d, H / 2 / d), 0, z * (1 + blur * j / ks))
        acc += cv2.warpAffine(img, m, (W // d, H // d), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    return cv2.resize(acc / ks, (W, H), interpolation=cv2.INTER_LINEAR) if d > 1 else acc


def join(a, b, kind, k, n, d):
    p = (k + 1) / (n + 1); e = ease(p)
    if kind == "whip":
        v = (ease(min(1, p + 0.5 / (n + 1))) - ease(max(0, p - 0.5 / (n + 1)))) * W
        s = np.concatenate([a, b] if d > 0 else [b, a], 1)
        x = int(round(e * W)) if d > 0 else int(round((1 - e) * W))
        r = max(3, int(v * 0.8) | 1)
        return cv2.blur(cv2.copyMakeBorder(s, 0, 0, r, r, cv2.BORDER_REFLECT), (r, 1))[:, r + x:r + x + W].astype(np.float32)
    if kind == "zoom":
        bl = 0.16 * np.sin(np.pi * p); m = ease(np.clip((p - 0.25) / 0.5, 0, 1))
        return zoomed(a, 1 + 0.9 * e, bl) * (1 - m) + zoomed(b, 1.35 - 0.35 * e, bl) * m
    x = a.astype(np.float32) * (1 - e) + b.astype(np.float32) * e
    if kind == "glow":
        g = np.sin(np.pi * p) ** 2
        x = x * (1 + 0.35 * g) + cv2.resize(cv2.GaussianBlur(cv2.resize(x, (270, 480)), (0, 0), 14), (W, H)) * 0.45 * g
    return x


yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
VIG = (1 - 0.20 * np.clip(((xx / W - .5) ** 2 * 1.5 + (yy / H - .5) ** 2 * 2.2) * 1.25, 0, 1) ** 1.2)[..., None]


def moody(x):
    """Matte teal-violet shadows, cream highlights, warm mids."""
    x = x + cv2.resize(cv2.GaussianBlur(np.clip(cv2.resize(x, (270, 480), interpolation=cv2.INTER_AREA) - 150, 0, None), (0, 0), 10), (W, H)) * 0.30
    y = np.clip(x * VIG / 255 * np.array([1.17, 0.985, 0.985], np.float32), 0, 1.3)
    y = np.where(y > 0.75, 0.75 + 0.25 * np.tanh((y - 0.75) / 0.25), y)
    L = (y @ np.array([0.114, 0.587, 0.299], np.float32))[..., None]
    y = L + (y - L) * 0.90
    y = y - 0.03 * np.sin(2 * np.pi * np.clip(y, 0, 1))
    sh, hi = (1 - np.clip(L, 0, 1)) ** 3, np.clip(L, 0, 1) ** 2
    y = y * 0.92 + sh * np.array([0.115, 0.036, 0.056], np.float32) - hi * np.array([0.045, 0.0, 0.015], np.float32)
    return np.clip(y * 255 + 0.5, 0, 255).astype(np.uint8)


def accents(x, s, k, n):
    """Punch zooms, whips and light hits at the edges of a shot, plus a constant slow push."""
    z, bl, dx, light = 1 + s.get("push", 0.05) * k / n, 0.0, 0.0, 1.0
    a, o = s.get("a"), s.get("z"); A, O = 7, 5
    if a in ("near", "far", "left", "right") and k < A:
        q = (1 - (k + 0.5) / A) ** 3
        if a == "near": z *= 1 + 0.9 * q; bl = 0.38 * q
        elif a == "far": z *= 1 - 0.42 * q; bl = 0.38 * q
        else: dx = (0.75 if a == "left" else -0.75) * q
    if o and k >= n - O:
        q = ((k - (n - O) + 1) / O) ** 2.6
        if o == "in": z *= 1 + 0.9 * q; bl = max(bl, 0.36 * q)
        elif o == "out": z *= 1 - 0.40 * q; bl = max(bl, 0.36 * q)
        else: dx = (-0.7 if o == "left" else 0.7) * q
    if a == "flash":
        if k == 0: return np.full((H, W, 3), (214, 232, 236), np.float32)
        light = 1 + 1.1 * np.exp(-(k - 1) / 2.6)
    elif a == "pop": light = 1 + 0.75 * np.exp(-k / 3.0)
    elif a == "flicker": light = (1.8, 1.7, 0.95, 1.0, 1.5, 1.25, 1.1)[k] if k < 7 else 1.0
    if "hit" in s and k >= s["hit"]: light = 1 + 1.0 * np.exp(-(k - s["hit"]) / 2.8)  # light burst inside the shot
    if z != 1 or bl: x = zoomed(x, z, bl)
    if dx:
        r = int(abs(dx) * W * 0.45) | 1; pad = int(abs(dx) * W) + r + 2
        b = cv2.blur(cv2.copyMakeBorder(x, 0, 0, pad, pad, cv2.BORDER_REFLECT), (r, 1)); j = pad - int(dx * W)
        x = b[:, j:j + W]
    return x.astype(np.float32) * light


def finish(x):
    """Halation on the lamps, gentle filmic contrast, vignette."""
    s = cv2.resize(x, (270, 480), interpolation=cv2.INTER_AREA)
    g = cv2.GaussianBlur(np.clip(s - 165, 0, None), (0, 0), 9) * np.array([0.55, 0.85, 1.1], np.float32)
    y = (x + cv2.resize(g, (W, H)) * 0.38) * VIG / 255
    y = np.where(y > 0.8, 0.8 + 0.2 * np.tanh((y - 0.8) / 0.2), y)
    y = y + 0.045 * np.sin(2 * np.pi * np.clip(y, 0, 1)) * -0.5
    y += np.array([0.004, 0.007, 0.012], np.float32) * (1 - np.clip(y, 0, 1))
    return np.clip(y * 255 + 0.5, 0, 255).astype(np.uint8)


def plan(ns):
    st, t = [], 0
    for i, n in enumerate(ns):
        if i: t -= SHOTS[i]["into"][1]
        st.append(t); t += n
    return st, t


def setup(tmp, ns):
    global V, ST, NS, TOTAL
    cv2.setNumThreads(1)
    V = [np.load(f"{tmp}/{i}.npy", mmap_mode="r") for i in range(len(ns))]; NS = ns; ST, TOTAL = plan(ns)


def up(i, k):
    f = V[i][k]
    if "crop" in SHOTS[i]:
        cx, cy, z = SHOTS[i]["crop"]; cw, ch = int(w / z), int(h / z)
        l, t = (int(np.clip(c * d - e / 2, 0, d - e)) for c, d, e in ((cx, w, cw), (cy, h, ch)))
        f = f[t:t + ch, l:l + cw]
    x = cv2.resize(f, (W, H), interpolation=cv2.INTER_CUBIC)
    return cv2.addWeighted(x, 1.45, cv2.GaussianBlur(x, (0, 0), 1.6), -0.45, 0)


def frame(t):
    a = [i for i in range(len(NS)) if ST[i] <= t < ST[i] + NS[i]]
    if len(a) == 1: 
        i = a[0]; k = t - ST[i]; x = up(i, k).astype(np.float32)
        if "beats" in SHOTS[i]: x = accents(x, SHOTS[i], k, NS[i])
    else:
        i, j = a; kind, n, *d = SHOTS[j]["into"]
        x = join(up(i, t - ST[i]), up(j, t - ST[j]), kind, t - ST[j], n, d[0] if d else 1)
    x = moody(x) if E.get("look") == "moody" else finish(x)
    f = min(1, (TOTAL - 1 - t) / E["fadeOut"], (t + 1) / 6 if E.get("fadeIn", True) else 1)
    if f < 1: x = (x * ease(f)).astype(np.uint8)
    return cv2.cvtColor(x, cv2.COLOR_BGR2RGB).tobytes()


def sound(ns):
    """The clips' own sound, pitched by the same ramps, plus soft air on the fast transitions."""
    st, total = plan(ns); N = total * SR // FPS; m = np.zeros((N, 2)); rng = np.random.default_rng(3)
    for i, s in enumerate(SHOTS):
        out, ts, _ = curve(s); a = ts[0]
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(a), "-t", str(ts[-1] - a + 0.1), "-i", f"{SRC}/{s['clip']}.mp4", "-vn",
                              "-af", "highpass=f=90,lowpass=f=9000", "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
        x = np.frombuffer(raw, np.float32).reshape(-1, 2); n = ns[i] * SR // FPS; t = np.arange(n) / SR
        q = np.interp(t, out, ts); sp = np.gradient(q, 1 / SR)
        y = np.stack([np.interp((q - a) * SR, np.arange(len(x)), x[:, c]) for c in (0, 1)], 1)
        y *= np.clip(10 ** (-21 / 20) / (np.sqrt((y ** 2).mean()) + 1e-6), 0.3, 5)
        y *= (np.clip(sp, 1, 8) ** -0.6)[:, None]
        fi = max(1, SHOTS[i]["into"][1] if i else 4) * SR // FPS; fo = max(1, SHOTS[i + 1]["into"][1] if i + 1 < len(ns) else E["fadeOut"]) * SR // FPS
        y[:fi] *= np.sin(np.linspace(0, np.pi / 2, fi))[:, None]; y[-fo:] *= np.cos(np.linspace(0, np.pi / 2, fo))[:, None]
        o = st[i] * SR // FPS; m[o:o + n] += y
        if i and (s["into"][0] in ("whip", "zoom") or s.get("a") in ("near", "far", "left", "right", "flash")):
            L = int(0.7 * SR); u = np.linspace(0, 1, L); z = rng.standard_normal((L, 2))
            F = np.fft.rfft(z, axis=0); fq = np.fft.rfftfreq(L, 1 / SR); F *= (np.exp(-(np.log(np.maximum(fq, 1) / 650) / 0.9) ** 2))[:, None]
            z = np.fft.irfft(F, L, axis=0); z /= np.abs(z).max()
            c = o + s["into"][1] * SR // FPS // 2 - int(0.55 * L); z *= (np.exp(-((u - 0.55) / 0.16) ** 2) * 0.12)[:, None]
            m[c:c + L] += z
    return m.astype(np.float32)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        with Pool(4) as p: ns = p.map(retime, [(i, tmp) for i in range(len(SHOTS))], 1)
        st, total = plan(ns)
        print("total", total / FPS, "s;", [(s["clip"], round(a / FPS, 2), round(n / FPS, 2)) for s, a, n in zip(SHOTS, st, ns)], flush=True)
        sound(ns).tofile(f"{tmp}/a.raw")
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                               "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", f"{tmp}/a.raw",
                               "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                               "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv",
                               "-af", "alimiter=limit=0.8:level=false", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", OUT], stdin=subprocess.PIPE)
        with Pool(4, setup, (tmp, ns)) as p:
            for b in p.imap(frame, range(total), 4): ff.stdin.write(b)
        ff.stdin.close(); assert ff.wait() == 0
