"""Speed ramping with optical-flow interpolation and motion blur."""
import cv2
import numpy as np
from vfxlib import audio
from vfxlib.core import SR, Clip, FrameSource, VfxError, probe

NAME, HELP = "speed-ramp", "eased speed changes inside a shot"
PRESETS = {  # position in the clip (0-1): speed
    "hero": [(0, 2.2), (.35, 2.2), (.5, .3), (.7, .3), (.85, 1.6), (1, 1.6)],
    "punch": [(0, 1), (.4, 3.5), (.5, .35), (.75, .35), (1, 1)],
    "in-out": [(0, 3), (.3, .5), (.7, .5), (1, 3)],
}


def add_args(p):
    p.add_argument("--input", required=True)
    p.add_argument("--ramp", help="'time:speed,time:speed,...' in source seconds, e.g. 0:1,1.2:0.3,2:2")
    p.add_argument("--preset", choices=list(PRESETS))
    p.add_argument("--around", type=float, help="source time the preset's slow moment is centred on")
    p.add_argument("--interpolate", default="flow", choices=["flow", "blend", "none"])
    p.add_argument("--blur", type=float, default=0.5, help="motion blur on fast parts (0 = off, 1 = full)")
    p.add_argument("--sound", default="ramp", choices=["ramp", "mute", "ramp+fx"], help="ramp bends the original audio with the picture")
    p.add_argument("--start", type=float, default=0.0)
    p.add_argument("--end", type=float)


def first(a):
    return a.input


def curve(keys, dur, step=1e-3):
    """Output time -> source time for eased speed keys."""
    ks = sorted(keys)
    if any(v <= 0 for _, v in ks):
        raise VfxError("Speeds must be above 0. For a full stop use bullet-time.")
    s = np.arange(0, dur + step, step)
    t = np.array([k for k, _ in ks])
    v = np.log([v for _, v in ks])
    i = np.clip(np.searchsorted(t, s, "right") - 1, 0, max(0, len(t) - 2))
    if len(t) == 1:
        sp = np.full(len(s), np.exp(v[0]))
    else:
        x = np.clip((s - t[i]) / np.maximum(t[i + 1] - t[i], 1e-6), 0, 1)
        sp = np.exp(v[i] + (v[i + 1] - v[i]) * x * x * (3 - 2 * x))
    out = np.concatenate([[0], np.cumsum(step / ((sp[1:] + sp[:-1]) / 2))])
    return s, out, sp


class Retimer:
    """Fractional-time frame access with flow interpolation."""

    def __init__(self, src, mode, H):
        self.src, self.mode, self.memo = src, mode, {}
        self.s = min(1.0, 540 / H)
        self.dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
        self.yx = np.mgrid[0:src.H, 0:src.W].astype(np.float32)

    def flow(self, k, a, b):
        if k not in self.memo:
            g = [cv2.cvtColor(cv2.resize(f, None, fx=self.s, fy=self.s, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY) for f in (a, b)]
            fw, bw = self.dis.calc(g[0], g[1], None), self.dis.calc(g[1], g[0], None)
            y, x = np.mgrid[0:fw.shape[0], 0:fw.shape[1]].astype(np.float32)
            err = np.abs(cv2.remap(bw, x + fw[..., 0], y + fw[..., 1], cv2.INTER_LINEAR, borderValue=99) + fw).max(2)
            sz = (self.src.W, self.src.H)
            up = lambda f: cv2.resize(f, sz, interpolation=cv2.INTER_LINEAR)
            self.memo = {k: (a, b, up(fw) / self.s, up(bw) / self.s, up(cv2.GaussianBlur((err > 2.5).astype(np.float32), (0, 0), 2)))}
        return self.memo[k]

    def __call__(self, x):
        """Frame at fractional source index x."""
        x = float(np.clip(x, 0, self.src.n - 1))
        k, f = int(x), x - int(x)
        if self.mode == "none" or f < .04 or f > .96 or k + 1 >= self.src.n:
            return self.src.get(int(round(x)))
        if self.memo and k in self.memo:
            a, b = self.memo[k][:2]
        else:
            a, b = self.src.get(k), self.src.get(k + 1)
        if self.mode == "blend":
            return cv2.addWeighted(a, 1 - f, b, f, 0)
        a, b, fw, bw, bad = self.flow(k, a, b)
        Y, X = self.yx
        A = cv2.remap(a, X - f * fw[..., 0], Y - f * fw[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        B = cv2.remap(b, X - (1 - f) * bw[..., 0], Y - (1 - f) * bw[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        o = cv2.addWeighted(A, 1 - f, B, f, 0)
        if bad.max() > .05:     # where flow is unreliable, show the nearest real frame instead of a warp
            w = np.clip(bad, 0, 1)[..., None]
            o = (o * (1 - w) + (a if f < .5 else b) * w).astype(np.uint8)
        return o


def bend(x, src_of_out, dur):
    """Varispeed audio following the picture."""
    t = np.arange(int(dur * SR)) / SR
    i = src_of_out(t) * SR
    y = np.stack([np.interp(i, np.arange(len(x)), x[:, c], left=0, right=0) for c in (0, 1)], 1).astype(np.float32)
    return y


def build(a, ctx):
    m = probe(a.input)
    native = min(m.fps or 30, 240)
    src = FrameSource(m, ctx.W, ctx.H, native, start=a.start, end=a.end, fit=ctx.fit, focus=ctx.focus, ctx=ctx)
    if m.is_image:
        raise VfxError("Speed ramping needs a video.")
    D = src.duration
    if bool(a.ramp) == bool(a.preset):
        raise VfxError("Give either --ramp or --preset.")
    if a.preset:
        k = PRESETS[a.preset]
        keys = [(p * D, v) for p, v in k]
        if a.around is not None:
            slow = min(v for _, v in k)
            c = np.mean([p for p, v in k if v == slow]) * D
            keys = [(np.clip(t + a.around - c, 0, D) if 0 < t < D else t, v) for t, v in keys]
    else:
        try:
            keys = [tuple(float(x) for x in q.split(":")) for q in a.ramp.split(",")]
            assert all(len(q) == 2 for q in keys)
        except (ValueError, AssertionError):
            raise VfxError("--ramp looks like 0:1,1.2:0.3,2:2 (source seconds : speed)")
        if max(k for k, _ in keys) > D + .05:
            raise VfxError(f"--ramp has a key at {max(k for k, _ in keys)}s but the clip lasts {D:.2f}s.")
    s, o, sp = curve(keys, D)
    total = float(o[-1])
    src_of = lambda t: np.interp(t, o, s)
    slow = sp.min()
    if slow * native < ctx.fps * .45 and a.interpolate == "flow":
        ctx.note(f"At {slow:.2f}x only {slow * native:.0f} real frames per second exist for a {ctx.fps:g} fps result; the rest are interpolated. Fast or crossing motion may smear. Shoot 100/120 fps for deep slow motion.")
    R = Retimer(src, a.interpolate, ctx.H)
    n = max(1, int(total * ctx.fps))

    def frame(i):
        t0, t1 = src_of(np.array([i, i + 1]) / ctx.fps) * native
        span = (t1 - t0) * a.blur
        if span < 1.2:
            return R(t0)
        k = int(min(12, np.ceil(span)))
        acc = np.zeros((ctx.H, ctx.W, 3), np.float32)
        for j in range(k):
            acc += src.get(int(round(t0 + span * j / k)))
        return (acc / k + .5).astype(np.uint8)

    au = None
    if a.sound != "mute" and m.has_audio:
        au = bend(audio.load(a.input, a.start, D), src_of, total)
    if a.sound == "ramp+fx":
        au = np.zeros((int(total * SR), 2), np.float32) if au is None else au
        fast = np.interp(np.arange(0, total, .02), o, sp)
        for j in np.nonzero((fast[1:] < 1) & (fast[:-1] >= 1))[0][:4]:
            for kd, g in (("whoosh", .5), ("subdrop", .4)):
                x, lead = audio.sfx(kd, seed=ctx.seed)
                audio.add(au, x, j * .02 - lead, g)
        au = np.tanh(au)
    return Clip(n / ctx.fps, frame, au, focus=float(np.interp(s[np.argmin(sp)], s, o)), sidecar=dict(keys=[[round(float(k), 3), v] for k, v in keys], source_seconds=round(D, 3)))
