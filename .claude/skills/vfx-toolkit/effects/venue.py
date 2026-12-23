"""Venue transformation: aligned before/after, or tracked screens, light and haze added to an empty room."""
import cv2
import numpy as np
from pathlib import Path
from vfxlib import audio, browser, track
from vfxlib.core import SR, Clip, FrameSource, VfxError, color, ease, open_clip, pair, quad, smooth
from .transition import Mixer

NAME, HELP = "venue-transform", "empty venue to event look"


def add_args(p):
    p.add_argument("--input", required=True, help="the empty venue: clip or photo")
    p.add_argument("--after", help="BEFORE/AFTER mode: photo or clip of the same venue, set up")
    p.add_argument("--points", help="matching points for hard alignments: 'x,y>x,y x,y>x,y ...' (before>after, 4 or more, 0-1)")
    p.add_argument("--style", default="wipe", choices=["wipe", "iris", "tiles", "ink", "particles"])
    p.add_argument("--screen", action="append", default=[], metavar="'QUAD=FILE'", help="DRESS mode: 'x,y x,y x,y x,y=content.mp4' puts content on a surface (repeatable)")
    p.add_argument("--beam", action="append", default=[], metavar="x,y,angle,#hex", help="light beam from a point; angle 0 is straight down (repeatable)")
    p.add_argument("--wash", help="room colour, e.g. #ff3a20")
    p.add_argument("--wash-strength", type=float, default=0.5)
    p.add_argument("--dim", type=float, default=0.45, help="how far the house lights go down (0-1)")
    p.add_argument("--haze", type=float, default=0.35)
    p.add_argument("--ref", type=float, default=0.0, help="time at which screens and beams were measured")
    p.add_argument("--at", type=float, default=1.2, help="when the change starts")
    p.add_argument("--duration", type=float, default=1.8, help="how long the change takes")
    p.add_argument("--length", type=float, default=6.0, help="total length when the venue is a photo")
    p.add_argument("--static", action="store_true", help="locked-off camera: skip tracking")
    p.add_argument("--allow-partial", action="store_true")
    p.add_argument("--start", type=float, default=0.0)
    p.add_argument("--end", type=float)
    p.add_argument("--sound", default="auto", choices=["auto", "none"])


def first(a):
    return a.input


def build(a, ctx):
    dress = bool(a.screen or a.beam or a.wash)
    if bool(a.after) == dress:
        raise VfxError("Choose one mode: --after FILE (real before/after footage), or any of --screen / --beam / --wash (add event lighting and screens to the empty room). "
                       "This tool does not invent furniture, stages or decoration; that needs an 'after' image, a 3D model or a generative model.")
    src = open_clip(a, ctx, a.input, start=a.start, end=a.end)
    n = int(a.length * ctx.fps) if src.m.is_image else src.n
    if (a.at + a.duration) * ctx.fps > n:
        raise VfxError(f"The change ends at {a.at + a.duration:.1f}s but the shot lasts {n / ctx.fps:.1f}s.")
    side = {}
    prog = lambda i: float(np.clip((i / ctx.fps - a.at) / a.duration, 0, 1))
    if a.after:
        aft = open_clip(a, ctx, a.after)
        r = int(a.ref * ctx.fps)
        A0, B0 = src.get(r).copy(), aft.get(0).copy()
        if a.points:
            pts = [p.split(">") for p in a.points.split()]
            if len(pts) < 4:
                raise VfxError("--points needs at least 4 pairs.")
            H, _ = cv2.findHomography(np.float32([pair(q) for _, q in pts]) * [ctx.W, ctx.H], np.float32([pair(p) for p, _ in pts]) * [ctx.W, ctx.H])
            side["alignment"] = "manual points"
        else:
            H, q, k = track.align_images(A0, B0)
            side["alignment"] = f"automatic, {k} matching features, {q:.0%} consistent"
        per = None
        if not src.m.is_image and not a.static:
            full = np.float32([[.03, .03], [.97, .03], [.97, .97], [.03, .97]])
            Hs, valid, conf = track.track_plane(src, a.ref, full, ctx, allow_partial=False)
            S = np.diag([ctx.W, ctx.H, 1.])
            per = [S @ h @ np.linalg.inv(S) for h in Hs]
            ctx.note("The camera move is matched with one plane for the whole room; near and far objects can drift apart on large moves. Locked-off or panning shots are best.")
        # fill the frame where the aligned 'after' does not reach
        cov = cv2.warpPerspective(np.full((ctx.H, ctx.W), 255, np.uint8), H, (ctx.W, ctx.H))
        z = 1.0
        while z < 1.6:
            w, h = int(ctx.W / z), int(ctx.H / z)
            x, y = (ctx.W - w) // 2, (ctx.H - h) // 2
            if (cov[y:y + h, x:x + w] > 250).mean() > .998:
                break
            z += .02
        else:
            raise VfxError("The 'after' view covers too little of the 'before' frame. Use footage framed more alike, or --points.")
        if z > 1:
            ctx.note(f"Both shots are zoomed {z:.2f}x so the aligned 'after' fills the frame.")
        Z = np.float32([[z, 0, ctx.W / 2 * (1 - z)], [0, z, ctx.H / 2 * (1 - z)]])
        mx = Mixer(ctx.W, ctx.H, a.style, soft=.18, angle=0, edge="#ffe2b0" if a.style in ("wipe", "iris", "ink") else None, seed=ctx.seed)

        def frame(i):
            A = src.get(i)
            p = prog(i)
            B = A
            if p > 0:
                M = H if per is None else per[min(i, n - 1)] @ np.linalg.inv(per[min(r, n - 1)]) @ H
                B = cv2.warpPerspective(aft.get(max(0, i - int(a.at * ctx.fps))), M, (ctx.W, ctx.H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            o = mx(A, B, p)
            return cv2.warpAffine(o, Z, (ctx.W, ctx.H), flags=cv2.INTER_CUBIC) if z > 1 else o
    else:
        track_it = not (src.m.is_image or a.static)
        W, H = ctx.W, ctx.H
        scr = []
        for s in a.screen:
            q, _, f = s.rpartition("=")
            if not Path(f).is_file():
                raise VfxError(f"Screen content not found: {f}")
            q = quad(q)
            e = q * [W, H]
            asp = (np.linalg.norm(e[1] - e[0]) + np.linalg.norm(e[2] - e[3])) / (np.linalg.norm(e[3] - e[0]) + np.linalg.norm(e[2] - e[1]))
            ch = int(min(1080, max(120, np.linalg.norm(e[3] - e[0]) * 1.3)))
            cw = int(ch * asp) // 2 * 2
            c = FrameSource(f, cw, ch, ctx.fps, ctx=ctx)
            if track_it:
                Hs, valid, conf = track.track_plane(src, a.ref, q, ctx, allow_partial=a.allow_partial)
                Q, vis = track.smooth_quads(Hs, valid, q) * [W, H], track.visibility(valid, ctx.fps)
            else:
                Q, vis = np.repeat((q * [W, H])[None], n, 0), np.ones(n)
            scr.append((c, Q, vis))
        beams = []
        for b in a.beam:
            v = b.split(",")
            if len(v) != 4:
                raise VfxError("--beam is x,y,angle,#hex")
            beams.append((np.float32([float(v[0]), float(v[1])]), np.radians(float(v[2])), color(v[3])))
        Hb = None
        if beams and track_it:
            Hb, vb, _ = track.track_plane(src, a.ref, np.float32([[.03, .03], [.97, .03], [.97, .97], [.03, .97]]), ctx, rigid=True, allow_partial=a.allow_partial)
        y, x = np.mgrid[0:H // 2, 0:W // 2].astype(np.float32) * 2
        g = np.random.default_rng(ctx.seed)
        noise = cv2.resize(cv2.GaussianBlur(g.standard_normal((80, 160)).astype(np.float32), (0, 0), 5), (W, H // 2 + 2), interpolation=cv2.INTER_CUBIC)
        noise = np.clip(.8 + noise / noise.std() * .16, .3, 1.3)
        wash = color(a.wash) / 255 if a.wash else None

        def frame(i):
            A = src.get(i)
            p = prog(i)
            if p <= 0:
                return A
            t, dn = i / ctx.fps, ease(p / .55)
            o = A.astype(np.float32) / 255
            L = o @ np.float32([.114, .587, .299])
            lit = (1 - smooth(.72, .95, A.max(2) / 255.))[..., None]        # screens and lamps emit light: do not dim or tint them
            o = o * (1 - a.dim * dn * lit)
            if wash is not None:
                w = a.wash_strength * ease((p - .15) / .6)
                fall = .55 + .45 * (1 - np.mgrid[0:H, 0:W][0] / H)
                o = o * (1 - .6 * w * lit) + (L * fall)[..., None] * wash * 1.25 * w * lit
            add = np.zeros((H // 2, W // 2, 3), np.float32)
            on = lambda k, m: smooth(.3 + .5 * k / max(1, m), .42 + .5 * k / max(1, m), p)
            for k, (c, Q, vis) in enumerate(scr):
                e = float(on(k, len(scr)) * vis[min(i, n - 1)])
                if e <= 0:
                    continue
                im = c.get(max(0, i - int(a.at * ctx.fps)) % c.n)
                M = cv2.getPerspectiveTransform(np.float32([[0, 0], [c.W, 0], [c.W, c.H], [0, c.H]]), np.float32(Q[min(i, n - 1)]))
                wp = cv2.warpPerspective(im, M, (W, H), flags=cv2.INTER_AREA).astype(np.float32) / 255
                al = cv2.GaussianBlur(cv2.warpPerspective(np.ones((c.H, c.W), np.float32), M, (W, H)), (0, 0), max(.6, ctx.k))[..., None] * e
                spill = cv2.GaussianBlur(cv2.resize(wp * al, (W // 8, H // 8), interpolation=cv2.INTER_AREA), (0, 0), H / 8 / 14)
                o = o * (1 - al) + wp * al
                add += cv2.resize(spill, (W // 2, H // 2)) * .55
            for k, (pt, an, col) in enumerate(beams):
                e = float(on(k, len(beams)))
                if e <= 0:
                    continue
                q = track._pts(Hb[min(i, n - 1)], [pt])[0] if Hb is not None else pt
                an = an + np.radians(7) * np.sin(t * 1.3 + k * 1.9)
                dx, dy = np.sin(an), np.cos(an)
                u, v = x - q[0] * W, y - q[1] * H
                al, ac = u * dx + v * dy, u * dy - v * dx
                wd = H * .008 + np.maximum(al, 0) * .16
                b = np.exp(-(ac / wd) ** 2 * 2.2) * np.exp(-np.maximum(al, 0) / (H * .5)) * (al > 0)
                src_glow = np.exp(-(u * u + v * v) / (H * .011) ** 2) * 1.6 + np.exp(-(u * u + v * v) / (H * .05) ** 2) * .3
                sh = int(t * 40 * ctx.k + k * 50) % (W // 2)
                nz = noise[:H // 2, sh:sh + W // 2]
                add += (b * nz * (.25 + a.haze) + src_glow)[..., None] * (col / 255) * e
            if a.haze > 0:
                add += cv2.resize(cv2.GaussianBlur(cv2.resize(add, (W // 16, H // 16), interpolation=cv2.INTER_AREA), (0, 0), H / 144), (W // 2, H // 2)) * a.haze * .8
            ad = cv2.resize(add, (W, H), interpolation=cv2.INTER_LINEAR)
            o = 1 - (1 - np.clip(o, 0, 1)) * np.exp(-ad)
            return (np.clip(o, 0, 1) * 255 + .5).astype(np.uint8)
    au = audio.load(a.input, a.start, n / ctx.fps) if src.m.has_audio else np.zeros((int(n / ctx.fps * SR), 2), np.float32)
    if a.sound == "auto":
        mid = a.at + a.duration * .45
        for k, t, g_, d in (("riser", mid, .35, min(1.6, max(.6, mid))), ("impact", mid, .5, None), ("shimmer", mid, .6, None)):
            x_, lead = audio.sfx(k, d, ctx.seed)
            audio.add(au, x_, t - lead, g_)
        au = np.tanh(au)
    return Clip(n / ctx.fps, frame, au, focus=a.at + a.duration * .6, sidecar=side)
