"""Logo reveals: Remotion (sweep, draw, assemble) and Three.js (extrude)."""
import cv2
import numpy as np
from pathlib import Path
from vfxlib import audio, browser
from vfxlib.core import SR, Clip, FrameSource, VfxError, color, ease

NAME, HELP = "logo", "animated logo reveal, over a colour, footage or transparent"


def add_args(p):
    p.add_argument("--logo", required=True, help="transparent PNG/WebP, SVG, or a logo on a flat background")
    p.add_argument("--style", default="sweep", choices=["sweep", "draw", "assemble", "extrude"])
    p.add_argument("--background", default="transparent", help="transparent, #rrggbb, or a video/image file")
    p.add_argument("--bg-start", type=float, default=0.0)
    p.add_argument("--bg-dim", type=float, default=0.35, help="darken footage behind the logo (0-1)")
    p.add_argument("--width", type=float, default=0.62, help="logo width as a share of the frame")
    p.add_argument("--duration", type=float, default=3.5)
    p.add_argument("--hold", type=float, default=1.3, help="seconds the finished logo stays")
    p.add_argument("--accent", default="#ffffff", help="colour of the light sweep or drawn line")
    p.add_argument("--tagline", default="")
    p.add_argument("--tagline-color", default="#ffffff")
    p.add_argument("--font-file")
    p.add_argument("--depth", type=float, default=0.14, help="thickness for extrude")
    p.add_argument("--sound", default="auto", choices=["auto", "none"])


def first(a):
    return a.background if Path(a.background).is_file() else None


def art(a, ctx, W, H, dur, hold):
    """RGBA sequence of the animation itself; also used by the reel editor."""
    logo = browser.load_logo(a.logo)
    n = int(round(dur * ctx.fps))
    asp = logo.shape[1] / logo.shape[0]
    if a.style == "extrude":
        if a.tagline:
            raise VfxError("--tagline is available with sweep, draw and assemble, not extrude.")
        shp, asp = browser.shapes(logo[..., 3])
        F, w = 1.6, min(a.width * W / H, .5 * asp)
        ps = []
        for i in range(n):
            x = min(1, i / ctx.fps / max(.5, dur - hold))
            e = 1 - (1 - x) ** 4
            an = np.radians(-100 * (1 - e) + 5 * (i / n - .5) * e)
            M = np.eye(4)
            M[:3, :3] = cv2.Rodrigues(np.float64([np.radians(6) * (1 - e), an, 0]))[0]
            M[2, 3] = -F * (1 + .9 * (1 - e))
            ps.append(M.ravel().tolist())
        return browser.render_page("text3d", dict(poses=ps, fps=ctx.fps, focal=F, shapes=shp, aspect=asp, scale=w / asp, material="matte", color=a.accent, depth=a.depth, lift=0,
                                                  shadow=0, intro="none", tIn=0, tOut=None, texture=browser.img_uri(logo)), W, H, n)
    paths = []
    if a.style == "draw":
        shp, asp = browser.shapes(logo[..., 3])
        d = lambda c: "M" + "L".join(f"{x + asp / 2:.4f} {.5 - y:.4f}" for x, y in c) + "Z"
        paths = [d(c) for s in shp for c in [s["outer"], *s["holes"]]]
        if len(paths) > 400:
            raise VfxError(f"This logo has {len(paths)} separate outlines, too many to draw cleanly. Use sweep or assemble.")
    return browser.render_remotion("Logo", dict(style=a.style, src=browser.img_uri(logo), aspect=asp, paths=paths, width=a.width, accent=a.accent, tagline=a.tagline, taglineColor=a.tagline_color,
                                                hold=hold, fontFile=browser.data_uri(a.font_file) if a.font_file else None, seed=ctx.seed), W, H, ctx.fps, n)


def sting(dur, hold, seed=1):
    au = np.zeros((int(dur * SR), 2), np.float32)
    land = max(.3, (dur - hold) * .72)
    for k, t, g in (("whoosh", land * .55, .5), ("impact", land, .45), ("shimmer", land, .7)):
        x, lead = audio.sfx(k, seed=seed)
        audio.add(au, x, t - lead, g)
    return audio.fade(au, 0, .25)


def build(a, ctx):
    if a.duration - a.hold < .5:
        raise VfxError("--duration must be at least 0.5s longer than --hold.")
    seq = art(a, ctx, ctx.W, ctx.H, a.duration, a.hold)
    alpha = a.background == "transparent"
    bg = None
    if not alpha:
        if Path(a.background).is_file():
            s = FrameSource(a.background, ctx.W, ctx.H, ctx.fps, start=a.bg_start, fit=ctx.fit, focus=ctx.focus, ctx=ctx)
            if s.duration < a.duration:
                raise VfxError(f"The background clip has {s.duration:.1f}s after --bg-start; the animation needs {a.duration:.1f}s.")
            bg = lambda i: (s.get(i) * (1 - a.bg_dim * ease(i / ctx.fps / .6))).astype(np.uint8)
        else:
            flat = np.full((ctx.H, ctx.W, 3), color(a.background), np.uint8)
            bg = lambda i: flat
    au = sting(a.duration, a.hold, ctx.seed) if a.sound == "auto" else None
    return Clip(a.duration, seq.get if alpha else lambda i: browser.over(bg(i), seq.get(i)), au, focus=(a.duration - a.hold) * .8, alpha=alpha)
