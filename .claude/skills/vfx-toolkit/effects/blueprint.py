"""Blueprint to reality: a technical line drawing draws itself, then becomes the real shot."""
import cv2
import numpy as np
from vfxlib import audio, track
from vfxlib.core import SR, Clip, FrameSource, VfxError, color, ease, open_clip, pair, smooth
from .transition import Mixer

NAME, HELP = "blueprint", "line drawing that becomes the finished venue or product"


def add_args(p):
    p.add_argument("--input", required=True, help="the real shot: clip or photo")
    p.add_argument("--plan", help="your real plan, sketch or render from the same viewpoint; without it the drawing is traced from the shot")
    p.add_argument("--points", help="align --plan by points: 'x,y>x,y ...' (plan>shot, 4 or more, 0-1)")
    p.add_argument("--draw", type=float, default=2.2, help="seconds to draw the lines")
    p.add_argument("--pause", type=float, default=0.4)
    p.add_argument("--reveal", type=float, default=1.4, help="seconds for the change to reality")
    p.add_argument("--style", default="wipe", choices=["wipe", "iris", "ink", "tiles"])
    p.add_argument("--direction", default="up", choices=["up", "down", "left", "right"])
    p.add_argument("--paper", default="#0b2f6b")
    p.add_argument("--ink", default="#e8f1ff")
    p.add_argument("--detail", type=float, default=0.5, help="0 = main lines only, 1 = fine detail")
    p.add_argument("--no-grid", action="store_true")
    p.add_argument("--length", type=float, default=7.0, help="total length when the input is a photo")
    p.add_argument("--start", type=float, default=0.0)
    p.add_argument("--end", type=float)
    p.add_argument("--sound", default="auto", choices=["auto", "none"])


def first(a):
    return a.input


def trace(img, detail):
    """Line strength 0-1 from an extended difference of Gaussians, with specks removed."""
    H = img.shape[0]
    k = H / 1920
    g = img
    for _ in range(3):
        g = cv2.bilateralFilter(g, 7, 34, 7)
    L = cv2.createCLAHE(2.2, (8, 8)).apply(cv2.cvtColor(g, cv2.COLOR_BGR2GRAY)).astype(np.float32) / 255
    s = (2.4 - 1.3 * detail) * k + .35
    e = np.maximum(0, cv2.GaussianBlur(L, (0, 0), s * 1.6) - cv2.GaussianBlur(L, (0, 0), s))
    e = e / (np.percentile(e, 99.2) + 1e-6)
    hi, lo = .62 - .30 * detail, .30 - .14 * detail
    n, lab, st, _ = cv2.connectedComponentsWithStats((e > lo).astype(np.uint8), connectivity=8)
    peak = np.zeros(n, np.float32)
    np.maximum.at(peak, lab.ravel(), e.ravel())
    span = np.maximum(st[:, 2], st[:, 3])
    keep = (peak > hi) & (span > H * (.030 - .018 * detail))
    keep[0] = False
    return np.clip((e - lo * .7) / .45, 0, 1) * keep[lab], lab, st, keep


def build(a, ctx):
    src = open_clip(a, ctx, a.input, start=a.start, end=a.end)
    W, H = ctx.W, ctx.H
    f0 = src.get(0).copy()
    T0 = a.draw + a.pause
    n = int(a.length * ctx.fps) if src.m.is_image else int(round(T0 * ctx.fps)) + src.n
    k0 = int(round(T0 * ctx.fps))
    if n / ctx.fps < T0 + a.reveal:
        raise VfxError(f"Drawing, pause and reveal take {T0 + a.reveal:.1f}s but only {n / ctx.fps:.1f}s are available.")
    paper, ink = color(a.paper), color(a.ink)
    if a.plan:
        P = open_clip(a, ctx, a.plan).get(0)
        if a.points:
            pts = [p.split(">") for p in a.points.split()]
            if len(pts) < 4:
                raise VfxError("--points needs at least 4 pairs.")
            M, _ = cv2.findHomography(np.float32([pair(p) for p, _ in pts]) * [W, H], np.float32([pair(q) for _, q in pts]) * [W, H])
            P = cv2.warpPerspective(P, M, (W, H), borderMode=cv2.BORDER_REPLICATE)
        g = cv2.cvtColor(P, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
        g = 1 - g if np.median(g) > .5 else g          # dark lines on white, or light lines on dark
        line = np.clip((g - np.median(g) - .06) / .45, 0, 1)
        n_, lab, st, _ = cv2.connectedComponentsWithStats((line > .15).astype(np.uint8), connectivity=8)
    else:
        line, lab, st, _ = trace(f0, a.detail)
        ctx.note("The drawing is traced from the footage itself. It is a visual effect, not a measured plan; pass --plan to use the real one.")
    if (line > .3).mean() < .002:
        raise VfxError("Almost no lines were found. Raise --detail, or use a sharper or brighter frame (--start).")
    # drawing order: every connected line grows from its own start; long lines begin first
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    rng = np.random.default_rng(ctx.seed)
    m = len(st)
    size = np.maximum(st[:, 2], st[:, 3]).astype(np.float32)
    order = np.argsort(np.argsort(-size + rng.normal(0, size.std() * .5, m))) / max(1, m - 1)
    begin = .62 * np.minimum(1, order * 1.0 + 0) * (size < H * .25) + .12 * rng.random(m)
    horiz = st[:, 2] > st[:, 3]
    u = np.where(horiz[lab], (x - st[lab, 0]) / np.maximum(1, st[lab, 2]), (y - st[lab, 1]) / np.maximum(1, st[lab, 3]))
    flip = rng.random(m) > .5
    u = np.where(flip[lab], 1 - u, u)
    due = (begin[lab] + u * (.34 + .0 * u)).astype(np.float32)
    # sheet
    base = np.ones((H, W, 3), np.float32) * paper
    r = np.hypot((x - W / 2) / W, (y - H / 2) / H)
    base *= (1.12 - .45 * r ** 1.6)[..., None]
    grid = np.zeros((H, W), np.float32)
    if not a.no_grid:
        s = max(8, W // 27)
        t = max(1, int(round(1.2 * ctx.k)))
        for q, v in ((s, .10), (s * 5, .16)):
            for o in range(t):
                grid[o::q] = np.maximum(grid[o::q], v)
                grid[:, o::q] = np.maximum(grid[:, o::q], v)
    glow = cv2.GaussianBlur(line, (0, 0), 5 * ctx.k)
    ang = dict(up=90, down=270, right=0, left=180)[a.direction]
    mx = Mixer(W, H, a.style, soft=.12, angle=ang, edge=a.ink, seed=ctx.seed)

    def sheet(t):
        q = t / max(.05, a.draw) * 1.12
        on = smooth(0, .05, q - due)
        head = np.exp(-((q - due - .02) / .03) ** 2) * (q < 1.1)
        gr = grid * np.clip(t / .5 * 1.6 - y / H * .6, 0, 1)
        v = np.clip(line * on * .95 + gr + cv2.GaussianBlur((line * head).astype(np.float32), (0, 0), 6 * ctx.k) * 1.6 + glow * on * .18, 0, 1.3)[..., None].astype(np.float32)
        return np.clip(base * (1 - np.minimum(v, 1)) + ink * v, 0, 255).astype(np.uint8)
    done = {}

    def frame(i):
        t = i / ctx.fps
        if i < k0:
            return sheet(t)
        p = (i - k0 + 1) / (a.reveal * ctx.fps)
        real = src.get(i - k0)
        if p >= 1:
            return real
        s = done.setdefault("s", sheet(99))
        # lines stay on top of the real image for a moment, then let go
        o = mx(s, real, p)
        w = (np.clip(line, 0, 1) * (1 - ease(p)) * .55)[..., None] * (mx.mask(p)[..., None])
        return np.clip(o * (1 - w) + ink * w, 0, 255).astype(np.uint8)

    au = np.zeros((int(n / ctx.fps * SR), 2), np.float32)
    if src.m.has_audio:
        audio.add(au, audio.fade(audio.load(a.input, a.start, src.duration), min(.6, a.reveal), .02), T0)
    if a.sound == "auto":
        for j, t in enumerate(np.arange(.08, a.draw, .11)):
            x_, _ = audio.sfx("tick", seed=j)
            audio.add(au, x_, t + rng.uniform(-.03, .03), rng.uniform(.10, .3))
        mid = T0 + a.reveal * .4
        for k, t, g_, d in (("riser", mid, .35, min(1.6, mid)), ("impact", mid, .5, None), ("shimmer", mid, .5, None)):
            x_, lead = audio.sfx(k, d, ctx.seed)
            audio.add(au, x_, t - lead, g_)
        au = np.tanh(au)
    return Clip(n / ctx.fps, frame, au, focus=T0 + a.reveal * .3)
