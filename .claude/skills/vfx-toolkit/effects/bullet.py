"""Bullet time. 'multicam' uses real cameras; 'parallax' re-projects one frozen frame from estimated depth."""
import cv2
import numpy as np
from vfxlib import ai, audio, browser
from vfxlib.core import SR, Clip, FrameSource, Unsupported, VfxError, ease, log, smooth

NAME, HELP = "bullet-time", "freeze a moment and move the camera around it"
MAX = 22


def add_args(p):
    p.add_argument("--input", required=True, nargs="+", help="one clip/photo (parallax) or 3+ synchronised cameras in order (multicam)")
    p.add_argument("--freeze", type=float, default=None, help="moment to freeze (s); default: middle")
    p.add_argument("--freeze-times", help="multicam: comma-separated freeze time per camera when clips are not in sync")
    p.add_argument("--hold", type=float, default=3.0, help="length of the frozen move (s)")
    p.add_argument("--angle", type=float, default=9, help=f"parallax: degrees to each side (max {MAX})")
    p.add_argument("--tilt", type=float, default=4)
    p.add_argument("--push", type=float, default=0.10, help="parallax: how far the camera moves in (0-0.3)")
    p.add_argument("--relief", type=float, default=1.9, help="parallax: far/near distance ratio of the scene")
    p.add_argument("--depth", help="your own depth map (white = near) instead of the MiDaS estimate")
    p.add_argument("--matte", help="your own subject mask (white = subject) instead of the U2-Net estimate")
    p.add_argument("--keep", default="center", choices=["center", "left", "right"], help="parallax: side of the picture that must not be cropped by the push-in, e.g. where a name begins")
    p.add_argument("--plate", help="your own clean background (the frozen frame without the subject), shown where the subject uncovers it")
    p.add_argument("--plate-margin", action="store_true", help="the plate continues 22%% beyond the frame on every side, so only the subject limits the framing")
    p.add_argument("--human", action="store_true", help="use the people matting model")
    p.add_argument("--no-layers", action="store_true", help="one continuous surface; for walls, stages and scenes without a clear subject")
    p.add_argument("--start", type=float, default=0.0)
    p.add_argument("--end", type=float)
    p.add_argument("--sound", default="auto", choices=["auto", "none"])


def first(a):
    return a.input[0]


def gray01(path, W, H, ctx):
    return cv2.cvtColor(FrameSource(path, W, H, ctx.fps, fit=ctx.fit, focus=ctx.focus).get(0), cv2.COLOR_BGR2GRAY).astype(np.float32) / 255


def parallax(a, ctx, fr, n):
    if not 0 < a.angle <= MAX:
        raise Unsupported(f"A single camera angle holds up to about {MAX} degrees each way; beyond that the image contains no information about the hidden sides. "
                          "For a wider orbit use several cameras (multicam) or a scene modelled by hand in Three.js.")
    H, W = fr.shape[:2]
    d = gray01(a.depth, W, H, ctx) if a.depth else ai.depth(fr)
    gw = 181
    gh = int(gw * H / W)
    pad = .22
    grid = lambda m: cv2.resize(m.astype(np.float32), (gw, gh), interpolation=cv2.INTER_AREA)
    tex = lambda m: cv2.copyMakeBorder(m, int(H * pad), int(H * pad), int(W * pad), int(W * pad), cv2.BORDER_REFLECT_101)
    enc = lambda g: browser.img_uri((np.clip(g, 0, 1) * 255).astype(np.uint8))
    layers, pivot_near = [], float(np.median(d[H // 4:3 * H // 4, W // 4:3 * W // 4]))
    if not a.no_layers:
        m = gray01(a.matte, W, H, ctx) if a.matte else ai.matte(fr, a.human)
        cover = float((m > .5).mean())
        if not .01 < cover < .75:
            if a.matte:
                raise VfxError(f"The matte covers {cover:.0%} of the frame; expected a subject between 1% and 75%.")
            ctx.note(f"No separable subject found (matte covers {cover:.0%}); using one continuous depth surface.")
        else:
            hard = cv2.dilate((m > .04).astype(np.uint8), np.ones((3, 3), np.uint8), iterations=max(2, int(9 * ctx.k)))
            s = 4
            small = cv2.inpaint(cv2.resize(fr, (W // s, H // s), interpolation=cv2.INTER_AREA), cv2.resize(hard, (W // s, H // s), interpolation=cv2.INTER_NEAREST), 6, cv2.INPAINT_TELEA)
            wide = None
            if a.plate and a.plate_margin:
                wide = cv2.imread(a.plate)
                if wide is None or abs(wide.shape[1] / wide.shape[0] - W / H) > .02:
                    raise VfxError("--plate-margin needs an image 1.44 times the frame in both directions, with the frame in its centre.")
                wide = cv2.resize(wide, (W + 2 * int(W * pad), H + 2 * int(H * pad)), interpolation=cv2.INTER_AREA)
            fill = wide[int(H * pad):int(H * pad) + H, int(W * pad):int(W * pad) + W] if wide is not None else FrameSource(a.plate, W, H, ctx.fps, fit=ctx.fit, focus=ctx.focus).get(0) if a.plate else cv2.resize(small, (W, H), interpolation=cv2.INTER_CUBIC)
            k = cv2.GaussianBlur(hard.astype(np.float32), (0, 0), 2)[..., None]
            back = (fr * (1 - k) + fill * k).astype(np.uint8)
            inside = m > .5
            dq = (np.clip(d, 0, 1) * 255).astype(np.uint8)
            db = cv2.inpaint(cv2.resize(dq, (gw, gh)), cv2.dilate(cv2.resize(hard, (gw, gh), interpolation=cv2.INTER_NEAREST), np.ones((5, 5), np.uint8)), 5, cv2.INPAINT_TELEA) / 255.
            sub = float(np.median(d[inside]))
            db = np.minimum(db, sub)
            w = cv2.GaussianBlur(inside.astype(np.float32), (0, 0), W / 60)
            df = cv2.GaussianBlur(np.where(inside, d, 0).astype(np.float32), (0, 0), W / 60) / np.maximum(w, 1e-3)
            df = np.where(w > .02, df, sub)
            layers = [dict(img=back, dep=db, alpha=None, wide=wide), dict(img=fr, dep=grid(df), alpha=m)]
            pivot_near = sub
    if not layers:
        layers = [dict(img=fr, dep=cv2.GaussianBlur(grid(d), (0, 0), 1.6), alpha=None)]
    out = []
    for l in layers:
        # the grid spans the padded area, so pad the depth the same way
        gp = cv2.resize(cv2.copyMakeBorder(l["dep"], int(gh * pad), int(gh * pad), int(gw * pad), int(gw * pad), cv2.BORDER_REPLICATE), (gw, gh), interpolation=cv2.INTER_AREA)
        t = tex(l["img"])
        if l.get("wide") is not None:
            t = l["wide"].copy()
            t[int(H * pad):int(H * pad) + H, int(W * pad):int(W * pad) + W] = l["img"]
        if l["alpha"] is not None:
            al = cv2.copyMakeBorder((l["alpha"] * 255).astype(np.uint8), int(H * pad), int(H * pad), int(W * pad), int(W * pad), cv2.BORDER_CONSTANT, value=0)
            t = np.dstack([t, al])
        solid = [0] * (gw * gh) if l.get("wide") is not None else None        # where the subject runs out of the picture its cut edge must stay out of view too
        if l["alpha"] is not None:
            ag = cv2.copyMakeBorder(grid(l["alpha"]), int(gh * pad), int(gh * pad), int(gw * pad), int(gw * pad), cv2.BORDER_REPLICATE)
            solid = (cv2.resize(ag, (gw, gh), interpolation=cv2.INTER_AREA) > .5).astype(int).ravel().tolist()
        out.append(dict(tex=browser.img_uri(t), depth=enc(gp), pad=pad, solid=solid))
    A, T, path = np.radians(a.angle), np.radians(a.tilt), []
    for i in range(n):
        x = i / max(1, n - 1)
        u, w = ease(x), np.sin(np.pi * ease(x)) ** 1.0
        path.append([float(A * np.sin(2 * np.pi * u)), float(T * np.sin(np.pi * u) ** 2), float(1 - a.push * w), 1.0])
    piv = 1 / (1 / a.relief + (1 - 1 / a.relief) * pivot_near)
    return browser.render_page("parallax", dict(layers=out, path=path, pivot=piv, far=a.relief, keep=a.keep, focal=1.25), W, H, n)


def multicam(fr, n):
    """Flow-interpolated sweep through real camera positions."""
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    H, W = fr[0].shape[:2]
    s = 480 / H
    g = [cv2.cvtColor(cv2.resize(f, None, fx=s, fy=s, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY) for f in fr]
    y, x = np.mgrid[0:g[0].shape[0], 0:g[0].shape[1]].astype(np.float32)
    F = []
    for i in range(len(fr) - 1):
        a, b = dis.calc(g[i], g[i + 1], None), dis.calc(g[i + 1], g[i], None)
        back = cv2.remap(b, x + a[..., 0], y + a[..., 1], cv2.INTER_LINEAR, borderValue=1e3)
        ok = float((np.abs(back + a).max(2) < 1.5).mean())
        log(f"cameras {i + 1}-{i + 2}: {ok:.0%} of the image matches")
        if ok < .45:
            raise Unsupported(f"Cameras {i + 1} and {i + 2} are too far apart to interpolate ({ok:.0%} consistent). Add cameras between them; 5-10 degrees apart works.")
        up = lambda f: cv2.resize(f, (W, H), interpolation=cv2.INTER_LINEAR) / s
        F.append((up(a), up(b)))
    Y, X = np.mgrid[0:H, 0:W].astype(np.float32)

    def get(i):
        p = ease(i / max(1, n - 1)) * (len(fr) - 1)
        k = min(int(p), len(fr) - 2)
        t = float(p - k)      # a numpy scalar would promote the maps to float64
        if t < 1e-3 or t > .999:
            return fr[k + (t > .5)]
        a, b = F[k]
        A = cv2.remap(fr[k], X - t * a[..., 0], Y - t * a[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        B = cv2.remap(fr[k + 1], X - (1 - t) * b[..., 0], Y - (1 - t) * b[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        return cv2.addWeighted(A, 1 - t, B, t, 0)
    return get


def build(a, ctx):
    if len(a.input) == 2:
        raise Unsupported("Two cameras are not enough for a sweep. Use one clip (parallax) or at least three cameras (multicam).")
    srcs = [FrameSource(p, ctx.W, ctx.H, ctx.fps, start=a.start, end=a.end, fit=ctx.fit, focus=ctx.focus, ctx=ctx) for p in a.input]
    s0, s1 = srcs[0], srcs[-1]
    still = s0.m.is_image
    ft = a.freeze if a.freeze is not None else (0 if still else s0.duration / 2)
    n = int(round(a.hold * ctx.fps))
    if len(srcs) > 2:
        ts = [float(x) for x in a.freeze_times.split(",")] if a.freeze_times else [ft] * len(srcs)
        if len(ts) != len(srcs):
            raise VfxError("--freeze-times needs one time per camera.")
        fr = [s.at(t).copy() for s, t in zip(srcs, ts)]
        mid = multicam(fr, n)
        k0, k1 = (0, 0) if still else (int(ts[0] * ctx.fps), int(ts[-1] * ctx.fps))
        kind = "multicam: every key view is a real camera"
    else:
        k0 = k1 = 0 if still else int(np.clip(ft * ctx.fps, 1, s0.n - 1))
        fz = s0.get(k0).copy()
        seq = parallax(a, ctx, fz, n)
        e = max(1, int(.1 * ctx.fps))

        def mid(i):  # hide sub-pixel differences between footage and re-projection at both joins
            w = 0. if still else max(1 - i / e, 1 - (n - 1 - i) / e, 0.)
            f = seq.get(i)[..., :3]
            return cv2.addWeighted(fz, w, f, 1 - w, 0) if w > 0 else f
        ctx.note("Parallax bullet time is a 2.5D re-projection of one frame from estimated depth, not a full 3D reconstruction; areas behind the subject are filled in.")
        kind = "2.5D parallax"
    tail = 0 if still else s1.n - k1
    total = k0 + n + tail

    def frame(i):
        if i < k0:
            return s0.get(i)
        return mid(i - k0) if i < k0 + n else s1.get(k1 + i - k0 - n)

    au = None
    t0, t1 = k0 / ctx.fps, (k0 + n) / ctx.fps
    if a.sound == "auto":
        au = np.zeros((int(total / ctx.fps * SR), 2), np.float32)
        if not still and s0.m.has_audio:
            audio.add(au, audio.fade(audio.load(a.input[0], a.start, max(.05, t0)), 0, .02), 0)
        if tail and s1.m.has_audio:
            audio.add(au, audio.fade(audio.load(a.input[-1], a.start + k1 / ctx.fps, tail / ctx.fps), .02, .02), t1)
        for k, t, g, d in (("subdrop", t0, .5, None), ("hum", t0, .6, a.hold), ("whoosh", t0 + a.hold * .3, .35, a.hold * .5), ("riser", t1, .35, min(1.4, a.hold * .5)), ("impact", t1, .4 if not still else 0, None)):
            x, lead = audio.sfx(k, d, ctx.seed)
            audio.add(au, x, t - lead, g)
        au = np.tanh(au)
    return Clip(total / ctx.fps, frame, au, focus=t0 + a.hold / 2, sidecar=dict(method=kind))
