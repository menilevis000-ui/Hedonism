"""Mask-based transitions between two shots."""
import cv2
import numpy as np
from vfxlib import audio, browser
from vfxlib.core import SR, Clip, FrameSource, VfxError, color, ease, open_clip, pair, smooth

NAME, HELP = "mask-transition", "move from one shot to the next through a mask"
STYLES = ["shape", "iris", "wipe", "ink", "tiles", "particles", "whip", "zoom", "matte"]


def add_args(p):
    p.add_argument("--input", required=True, nargs=2, metavar=("A", "B"))
    p.add_argument("--style", default="shape", choices=STYLES)
    p.add_argument("--shape", help="PNG/SVG logo, or text:YOUR WORD, for --style shape")
    p.add_argument("--matte", help="black/white clip for --style matte: white shows B")
    p.add_argument("--at", type=float, help="time in A where the transition is centred (default: end of A)")
    p.add_argument("--start-b", type=float, default=0.0)
    p.add_argument("--duration", type=float, default=0.9)
    p.add_argument("--center", default="0.5,0.45")
    p.add_argument("--angle", type=float, default=20, help="direction of wipe, tiles and particles in degrees")
    p.add_argument("--softness", type=float, default=0.25)
    p.add_argument("--edge", help="edge light colour (#rrggbb)")
    p.add_argument("--font-file")
    p.add_argument("--sound", default="auto", choices=["auto", "none"])


def first(a):
    return a.input[0]


class Mixer:
    def __init__(self, W, H, style, shape=None, center=(.5, .45), angle=20, soft=.25, edge=None, seed=7, font_file=None):
        self.W, self.H, self.style, self.c, self.edge = W, H, style, (center[0] * W, center[1] * H), color(edge) if edge else None
        self.soft = max(.01, soft)
        self.y, self.x = np.mgrid[0:H, 0:W].astype(np.float32)
        a = np.radians(angle)
        self.dir = np.cos(a), -np.sin(a)
        p = self.x * self.dir[0] + self.y * self.dir[1]
        self.ramp = (p - p.min()) / np.ptp(p)
        g = np.random.default_rng(seed)
        self.g = g
        if style == "ink":
            m = sum(cv2.resize(cv2.GaussianBlur(g.standard_normal((H // k + 8, W // k + 8)).astype(np.float32), (0, 0), 3), (W, H), interpolation=cv2.INTER_CUBIC) * w for k, w in ((24, 1.), (9, .5), (4, .28)))
            r = np.hypot(self.x - self.c[0], self.y - self.c[1])
            m = (m - m.mean()) / m.std() * .13 + r / r.max()
            self.field = np.argsort(np.argsort(m[::4, ::4].ravel())).reshape(m[::4, ::4].shape).astype(np.float32)
            self.field = cv2.resize(self.field / self.field.max(), (W, H), interpolation=cv2.INTER_CUBIC)
        elif style == "tiles":
            s = max(2, W // 9)
            t = self.ramp[s // 2::s, s // 2::s]
            t = t * .75 + g.random(t.shape) * .25
            self.field = np.repeat(np.repeat(t, s, 0), s, 1)
            self.field = cv2.copyMakeBorder(self.field, 0, max(0, H - self.field.shape[0]), 0, max(0, W - self.field.shape[1]), cv2.BORDER_REPLICATE)[:H, :W].astype(np.float32)
        elif style == "shape":
            if not shape:
                raise VfxError("--style shape needs --shape logo.png or --shape text:WORD")
            al = browser.raster_text(shape[5:], font_file=font_file)[..., 3] if shape.startswith("text:") else browser.load_logo(shape)[..., 3]
            d = cv2.distanceTransform((al > 127).astype(np.uint8), cv2.DIST_L2, 5)
            _, self.r, _, self.p = cv2.minMaxLoc(d)
            self.al = al
            self.s0 = .62 * W / al.shape[1]
            far = max(np.hypot(self.c[0] - x, self.c[1] - y) for x in (0, W) for y in (0, H))
            self.s1 = far / self.r * 1.06
            self.mid = np.float32([al.shape[1] / 2, al.shape[0] / 2])
        elif style == "particles":
            st = max(3, round(H / 1920 * 6))
            gy, gx = np.mgrid[st // 2:H:st, st // 2:W:st]
            self.px, self.py, self.st = gx.ravel(), gy.ravel(), st
            n = self.px.size
            blk = cv2.resize(g.random((H // 40 + 1, W // 40 + 1)).astype(np.float32), (W, H), interpolation=cv2.INTER_NEAREST)
            self.field = np.clip(self.ramp * .72 + blk * .16 + .0, 0, .88)
            self.t0 = self.field[self.py, self.px] * .6
            self.v = np.stack([self.dir[0] + g.normal(0, .35, n), self.dir[1] + g.normal(0, .35, n) - .35]) * g.uniform(.4, 1.3, n)
            self.ph, self.tw = g.uniform(0, 6.28, n), g.uniform(6, 26, n)

    def mask(self, p):
        """Alpha of B for progress p."""
        if self.style == "iris":
            r = np.hypot(self.x - self.c[0], self.y - self.c[1])
            R = np.hypot(self.W, self.H)
            f = self.soft * .25 * R
            return smooth(0, 1, (ease(p) * (R + f) - r) / f)
        if self.style in ("wipe", "ink"):
            s = self.soft * (.6 if self.style == "wipe" else .25)
            e = ease(p) if self.style == "wipe" else p
            f = self.ramp if self.style == "wipe" else self.field
            return smooth(0, 1, (e * (1 + s) - f) / s)
        if self.style == "tiles":
            return smooth(0, .22, p * 1.25 - self.field)
        if self.style == "shape":
            grow = min(1, p / .3)
            z = max(0, (p - .3) / .7) ** 2.2
            s = self.s0 * (1 - (1 - grow) ** 3) if z == 0 else self.s0 * (self.s1 / self.s0) ** z
            if s < 1e-3:
                return np.zeros((self.H, self.W), np.float32)
            q = min(1, z * 6)   # drift from the visual centre to the widest solid part, so the zoom ends inside it
            a = self.mid * (1 - q) + np.float32(self.p) * q
            M = np.float32([[s, 0, self.c[0] - a[0] * s], [0, s, self.c[1] - a[1] * s]])
            return cv2.warpAffine(self.al, M, (self.W, self.H), flags=cv2.INTER_AREA if s < .5 else cv2.INTER_LINEAR).astype(np.float32) / 255

    def __call__(self, A, B, p, m=None):
        p = float(np.clip(p, 0, 1))
        if p <= 0:
            return A
        if p >= 1:
            return B
        if self.style == "whip":
            k = max(3, int(self.W * .28 * np.sin(np.pi * p))) | 1
            o = ease(p)
            dx = int(round(o * self.W))
            f = np.hstack([A, B])[:, dx:dx + self.W]
            return cv2.blur(cv2.blur(f, (k, 1)), (k // 2 | 1, 1))
        if self.style == "zoom":
            f, z = (A, 1 + 1.3 * (p / .5) ** 2.5) if p < .5 else (B, 1 + 1.3 * ((1 - p) / .5) ** 2.5)
            acc = 0
            for j in range(6):
                zz = z * (1 + .05 * j * (z - 1))
                acc = acc + cv2.warpAffine(f, np.float32([[zz, 0, self.c[0] * (1 - zz)], [0, zz, self.c[1] * (1 - zz)]]), (self.W, self.H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
            return np.clip(acc / 6 * (1 + .35 * np.exp(-((p - .5) / .07) ** 2)), 0, 255).astype(np.uint8)
        if self.style == "particles":
            return self._particles(A, B, p)
        if m is None:
            m = self.mask(p)
        w = m[..., None].astype(np.float32)
        o = A * (1 - w) + B * w
        if self.edge is not None:
            e = np.exp(-((m - .5) / (.09 if self.style in ("wipe", "iris") else .3)) ** 2)      # a thin line, however soft the mask is
            e = e + cv2.GaussianBlur(e, (0, 0), self.H / 190) * 1.3
            o += e[..., None] * self.edge * .9
        return np.clip(o, 0, 255).astype(np.uint8)

    def _particles(self, A, B, p):
        W, H = self.W, self.H
        gone = smooth(0, .015, p - self.field * .6)[..., None].astype(np.float32)
        o = A * (1 - gone) + B * gone
        age = p - self.t0
        life = .34
        q = age / life
        on = (q > 0) & (q < 1)
        if on.any():
            a, v = age[on], self.v[:, on]
            D = H * 1.9
            X = self.px[on] + v[0] * D * a ** 1.7 + np.sin(self.ph[on] + a * 14) * H * .03 * a / life
            Y = self.py[on] + v[1] * D * a ** 1.7 + np.cos(self.ph[on] * 1.7 + a * 12) * H * .03 * a / life
            s = np.maximum(1, self.st * (1.05 - .7 * q[on]))
            tw = .7 + .55 * np.abs(np.sin(self.ph[on] + a * self.tw[on] * 6))
            c = A[self.py[on], self.px[on]].astype(np.float32) * tw[:, None] + 6
            al = np.clip((1 - q[on]) * 1.8, 0, 1)
            x0, x1 = (np.clip(np.round(X + k * s / 2), 0, W).astype(int) for k in (-1, 1))
            y0, y1 = (np.clip(np.round(Y + k * s / 2), 0, H).astype(int) for k in (-1, 1))
            S = (H + 1) * (W + 1)

            def box(w):
                b = np.bincount(y0 * (W + 1) + x0, w, S) + np.bincount(y1 * (W + 1) + x1, w, S) - np.bincount(y0 * (W + 1) + x1, w, S) - np.bincount(y1 * (W + 1) + x0, w, S)
                return np.cumsum(np.cumsum(b.reshape(H + 1, W + 1), 0), 1)[:H, :W].astype(np.float32)
            L = box(al)
            C = np.dstack([box(al * c[:, k]) for k in range(3)]) / np.maximum(L, 1e-3)[..., None]
            w = np.where(L > 1e-3, 1 - np.exp(-1.8 * L), 0)[..., None]
            o = o * (1 - w) + C * w
        return np.clip(o, 0, 255).astype(np.uint8)


def build(a, ctx):
    A, B = open_clip(a, ctx, a.input[0]), open_clip(a, ctx, a.input[1], start=a.start_b)
    da = 2.0 if A.m.is_image else A.duration
    db = 2.0 if B.m.is_image else B.duration
    at = a.at if a.at is not None else da - a.duration / 2
    t0 = at - a.duration / 2
    if t0 < 0 or at + a.duration / 2 > da + 1.5 / ctx.fps or a.duration > db:
        raise VfxError(f"A {a.duration:.2f}s transition centred at {at:.2f}s does not fit: A lasts {da:.2f}s and B {db:.2f}s.")
    if a.style == "matte" and not a.matte:
        raise VfxError("--style matte needs --matte.")
    mx = Mixer(ctx.W, ctx.H, a.style, a.shape, pair(a.center), a.angle, a.softness, a.edge, ctx.seed, a.font_file)
    mt = open_clip(a, ctx, a.matte) if a.style == "matte" else None
    k0, nt = int(round(t0 * ctx.fps)), max(2, int(round(a.duration * ctx.fps)))
    n = k0 + int(db * ctx.fps)

    def frame(i):
        if i < k0:
            return A.get(i)
        if i >= k0 + nt:
            return B.get(i - k0)
        p = (i - k0 + 1) / (nt + 1)
        m = cv2.cvtColor(mt.get(int(p * min(mt.n - 1, nt))), cv2.COLOR_BGR2GRAY).astype(np.float32) / 255 if mt else None
        return mx(A.get(i), B.get(i - k0), p, m)

    au = np.zeros((int(n / ctx.fps * SR), 2), np.float32)
    for m, t, s, d in ((A.m, 0, 0, t0 + a.duration), (B.m, t0, a.start_b, db)):
        if m.has_audio:
            audio.add(au, audio.fade(audio.load(m.path, s, d), a.duration if t else .01, a.duration if not t else .02), t)
    if a.sound == "auto":
        x, lead = audio.sfx("shimmer" if a.style == "particles" else "whoosh", max(.5, a.duration * (1.4 if a.style == "particles" else 1)), ctx.seed)
        audio.add(au, x, at - (lead or a.duration * .5), .6)
    return Clip(n / ctx.fps, frame, np.tanh(au) if np.abs(au).max() > 1 else au, focus=at)
