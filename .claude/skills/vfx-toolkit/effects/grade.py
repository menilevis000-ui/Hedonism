"""Cinematic grade: generated 3D LUT plus halation, grain, vignette and bars."""
import hashlib
import cv2
import numpy as np
from pathlib import Path
from vfxlib import audio
from vfxlib.core import _unique, Clip, VfxError, log, open_clip, smooth

NAME, HELP = "grade", "cinematic colour grading"
# lift / gamma / gain as RGB, contrast, saturation, shadow tint, highlight tint
LOOKS = {
    "clean": dict(con=1.06, sat=1.05, sh=(0, 0, .004), hi=(.006, .003, 0)),
    "teal-orange": dict(con=1.14, sat=1.06, sh=(-.030, .010, .034), hi=(.040, .008, -.034)),
    "gala-gold": dict(con=1.12, sat=1.02, sh=(.006, -.002, .008), hi=(.045, .020, -.030)),
    "concert": dict(con=1.24, sat=1.20, sh=(-.012, -.010, .030), hi=(.010, .000, .012)),
    "corporate-cool": dict(con=1.08, sat=.96, sh=(-.012, .000, .016), hi=(-.006, .004, .010)),
    "film": dict(con=1.10, sat=.92, sh=(.004, .012, .010), hi=(.026, .014, -.018), fade=.035),
    "noir": dict(con=1.30, sat=0.0, sh=(0, 0, 0), hi=(0, 0, 0)),
}
TEX = {"clean": (0, 0, 0), "teal-orange": (.25, .25, .25), "gala-gold": (.4, .15, .25), "concert": (.5, .2, .3), "corporate-cool": (0, 0, .1), "film": (.4, .6, .35), "noir": (.2, .7, .45)}


def add_args(p):
    p.add_argument("--input", required=True)
    p.add_argument("--look", default="teal-orange", choices=list(LOOKS))
    p.add_argument("--strength", type=float, default=0.85)
    p.add_argument("--lut", help="your own .cube look instead of --look")
    p.add_argument("--input-lut", help=".cube that converts log footage (D-Log M, S-Log3, V-Log...) to Rec.709; use the camera maker's file")
    p.add_argument("--exposure", type=float, default=0.0, help="stops")
    p.add_argument("--temperature", type=float, default=0.0, help="-1 cooler .. 1 warmer")
    p.add_argument("--no-balance", action="store_true", help="skip the automatic exposure and white balance")
    p.add_argument("--glow", type=float, help="halation on highlights (0-1)")
    p.add_argument("--grain", type=float, help="0-1")
    p.add_argument("--vignette", type=float, help="0-1")
    p.add_argument("--bars", type=float, default=0.0, help="letterbox bars, share of height in total")
    p.add_argument("--compare", action="store_true", help="split screen, original on the left")
    p.add_argument("--start", type=float, default=0.0)
    p.add_argument("--end", type=float)


def first(a):
    return a.input


def tag(*v):
    return hashlib.sha256(repr(v).encode()).hexdigest()[:10]


def measure(src, n=12):
    fr = np.concatenate([cv2.resize(src.get(int(i)), (96, 170), interpolation=cv2.INTER_AREA).reshape(-1, 3) for i in np.linspace(0, min(src.n, 10 ** 6) - 1, 1 if src.m.is_image else n)])[:, ::-1] / 255.
    L = fr @ [.2126, .7152, .0722]
    mx, mn = fr.max(1), fr.min(1)
    neutral = ((mx - mn) < .16) & (L > .15) & (L < .92)
    sat = float(((mx - mn) / np.maximum(mx, .05))[L > .08].mean()) if (L > .08).any() else 1
    return dict(lo=float(np.percentile(L, .7)), hi=float(np.percentile(L, 99.3)), mid=float(np.median(L)), grey=fr[neutral].mean(0) if neutral.mean() > .04 else None, sat=sat, flat=float(np.percentile(L, 97) - np.percentile(L, 3)))


def look(rgb, name, strength=1.0, bal=None, exposure=0.0, temp=0.0):
    """Colour transform on RGB 0-1, any shape (..., 3)."""
    x = np.asarray(rgb, np.float32)
    if bal:
        lo, hi = min(bal["lo"], .06) * .8, max(bal["hi"], .72)
        x = np.clip((x - lo) / (hi - lo), 0, 1.2) * min(1., hi + .12) if hi < .95 or lo > .01 else x
        if bal["grey"] is not None and bal["sat"] < .45:        # leave coloured stage light alone
            g = bal["grey"]
            x = x * (1 + (np.clip(g.mean() / g, .85, 1.18) - 1) * .6)
    x = np.maximum(x, 0)
    if exposure:
        x = (x ** 2.2 * 2 ** exposure) ** (1 / 2.2)
    if temp:
        x = x * np.float32([1 + .10 * temp, 1, 1 - .10 * temp])
    base = np.clip(x, 0, 1)
    x = np.where(x > .8, .8 + .2 * np.tanh((x - .8) / .2), x)     # soft shoulder instead of clipping
    P = LOOKS[name]
    c = P["con"]
    y = np.where(x < .42, .42 * (x / .42) ** c, 1 - .58 * (np.clip(1 - x, 0, 1) / .58) ** c)
    L = (y @ np.float32([.2126, .7152, .0722]))[..., None]
    s = P["sat"]
    mx, mn = y.max(-1, keepdims=True), y.min(-1, keepdims=True)
    chroma = (mx - mn) / np.maximum(mx, 1e-4)
    if s > 0:
        s = 1 + (s - 1) * (1 - chroma)                 # vibrance: already saturated colours move least
    y = L + (y - L) * s
    wsh, whi = (1 - smooth(0, .55, L)), smooth(.35, 1, L)
    skin = np.exp(-(((x[..., :1] - x[..., 1:2]) - .16) / .10) ** 2 - (((x[..., 1:2] - x[..., 2:]) - .09) / .09) ** 2) * smooth(.2, .4, L)
    y = y + (wsh * np.float32(P["sh"]) * 2 * smooth(0, .12, L) + whi * np.float32(P["hi"]) * 1.6 * (1 - smooth(.93, 1, L))) * (1 - .55 * skin)
    if P.get("fade"):
        y = P["fade"] + y * (1 - P["fade"] * 1.3)
    return np.clip(base + (np.clip(y, 0, 1) - base) * strength, 0, 1)


def write_cube(path, fn, n=33):
    g = np.linspace(0, 1, n, dtype=np.float32)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")
    v = fn(np.stack([r, gg, b], -1)).reshape(-1, 3)
    path.write_text(f'TITLE "{path.stem}"\nLUT_3D_SIZE {n}\n' + "\n".join("%.6f %.6f %.6f" % tuple(q) for q in v) + "\n")
    return path


def esc(p):
    return str(Path(p).resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'").replace(",", "\\,")


def finish(o, i, k, glow, grain, vig, bars, seed, V):
    H, W = o.shape[:2]
    if glow > 0:
        s = cv2.resize(o, (W // 4, H // 4), interpolation=cv2.INTER_AREA).astype(np.float32)
        hot = np.maximum(s - 175, 0) * 3.0 * (s.max(2, keepdims=True) > 175)
        g = cv2.GaussianBlur(hot, (0, 0), 7 * k) * .5 + cv2.GaussianBlur(hot, (0, 0), 24 * k) * .5
        g = cv2.resize(g * np.float32([.55, .72, 1.0]), (W, H), interpolation=cv2.INTER_LINEAR) * glow * .55
        o = 255 - (255 - o.astype(np.float32)) * (1 - np.clip(g, 0, 255) / 255)
    if vig > 0:
        o = o * (1 - vig * .75 * V)[..., None]
    if grain > 0:
        g = np.random.default_rng(seed * 1000 + i).standard_normal((int(H / max(1, 1.5 * k)), int(W / max(1, 1.5 * k)))).astype(np.float32)
        g = cv2.resize(g, (W, H), interpolation=cv2.INTER_LINEAR)
        L = cv2.cvtColor(np.clip(o, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
        o = o + (g * (.35 + 2.6 * L * (1 - L)) * grain * 9)[..., None]
    o = np.clip(o, 0, 255).astype(np.uint8)
    if bars > 0:
        b = int(H * bars / 2)
        o[:b] = o[H - b:] = 0
    return o


def build(a, ctx):
    raw = open_clip(a, ctx, a.input, start=a.start, end=a.end)
    pre = f"lut3d=file='{esc(a.input_lut)}':interp=tetrahedral," if a.input_lut else ""
    probe_src = open_clip(a, ctx, a.input, start=a.start, end=a.end, vf_extra=pre.rstrip(","))
    b = measure(probe_src)
    probe_src.close()
    if not a.input_lut and b["flat"] < .38 and b["sat"] < .22:
        ctx.note("This footage looks like a flat/log profile. Pass the camera maker's conversion with --input-lut for correct colour; a creative look alone will not fix it.")
    if a.lut:
        for f in (a.lut,):
            if not Path(f).is_file():
                raise VfxError(f"LUT not found: {f}")
        cube = Path(a.lut)
        if a.strength < 1:
            ctx.note("--strength, --exposure, --temperature and balance apply to built-in looks only; your LUT is used at full strength.")
        t = (0, 0, 0)
    else:
        cube = write_cube(ctx.cache / f"look-{a.look}-{tag(a.input, a.look, a.strength, a.exposure, a.temperature, a.no_balance, a.start, a.end)}.cube",
                          lambda x: look(x, a.look, a.strength, None if a.no_balance else b, a.exposure, a.temperature))
        t = TEX[a.look]
        if not ctx.preview:
            keep = _unique(Path(a.out_dir), f"{Path(a.input).stem[:40]}_{a.look}", ".cube")
            keep.write_text(cube.read_text())
            log(f"LUT     {keep} (use it in any editor)")
    gl, gr, vg = (d if v is None else v for v, d in zip((a.glow, a.grain, a.vignette), t))
    src = open_clip(a, ctx, a.input, start=a.start, end=a.end, vf_extra=f"format=gbrp10le,{pre}lut3d=file='{esc(cube)}':interp=tetrahedral")
    y, x = np.mgrid[-1:1:ctx.H * 1j, -1:1:ctx.W * 1j].astype(np.float32)
    V = smooth(.45, 1.45, np.hypot(x, y)).astype(np.float32)
    n = int(4 * ctx.fps) if src.m.is_image else src.n

    def frame(i):
        o = finish(src.get(i), i, ctx.k, gl, gr, vg, a.bars, ctx.seed, V)
        if a.compare:
            o = o.copy()
            o[:, :ctx.W // 2] = raw.get(i)[:, :ctx.W // 2]
            o[:, ctx.W // 2 - 1:ctx.W // 2 + 1] = 255
        return o
    return Clip(n / ctx.fps, frame, audio.load(a.input, a.start, src.duration) if src.m.has_audio else None, focus=n / ctx.fps / 2)
