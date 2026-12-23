"""Extruded text or logo locked to a tracked surface."""
import cv2
import numpy as np
from vfxlib import ai, audio, browser, track
from vfxlib.core import Clip, FrameSource, VfxError, open_clip, pair, quad

NAME, HELP = "text-track", "3D text or logo locked to a surface in the shot"


def add_args(p):
    p.add_argument("--input", required=True)
    p.add_argument("--text", help="use \\n for a line break; Hebrew and mixed text are shaped correctly")
    p.add_argument("--logo", help="PNG/SVG to extrude instead of text")
    p.add_argument("--region", help="x,y,w,h (0-1) of a surface that faces the camera at --ref")
    p.add_argument("--quad", help="four corners of a real rectangle in the scene, for true perspective")
    p.add_argument("--ref", type=float, default=0.0, help="time (s, after --start) at which region/quad was measured")
    p.add_argument("--height", type=float, default=0.09, help="line height as a share of frame height")
    p.add_argument("--offset", default="0,0", help="shift on the surface, in frame heights (x right, y up)")
    p.add_argument("--material", default="matte", choices=["matte", "gold", "chrome", "neon"])
    p.add_argument("--color", default="#ffffff")
    p.add_argument("--depth", type=float, default=0.16, help="extrusion as a share of line height")
    p.add_argument("--lift", type=float, default=0.0, help="distance off the surface, in frame heights")
    p.add_argument("--shadow", type=float, default=0.4)
    p.add_argument("--intro", default="rise", choices=["rise", "flip", "drop", "none"])
    p.add_argument("--in", dest="t_in", type=float, default=0.3)
    p.add_argument("--out", dest="t_out", type=float)
    p.add_argument("--font", default="")
    p.add_argument("--font-file")
    p.add_argument("--spacing", type=float, default=0.03, help="letter spacing in em")
    p.add_argument("--weight", type=int, default=800)
    p.add_argument("--focal", type=float, help="lens focal length in frame heights (default: solved from --quad, else 1.2)")
    p.add_argument("--matte", help="black/white clip or image: white parts stay in front of the text")
    p.add_argument("--subject-in-front", action="store_true", help="keep the main subject in front using the 'matte' model")
    p.add_argument("--rigid", action="store_true", help="track move/scale/rotate only; steadier on small or soft regions")
    p.add_argument("--allow-partial", action="store_true")
    p.add_argument("--start", type=float, default=0.0)
    p.add_argument("--end", type=float)
    p.add_argument("--no-audio", action="store_true")


def first(a):
    return a.input


def solve_plane(q, A, focal):
    """Object corners (units: frame heights at the surface), start pose and focal length for a quad in 0-1 units."""
    img = (q - .5) * [A, 1]
    H = cv2.getPerspectiveTransform(np.float32([[0, 0], [1, 0], [1, 1], [0, 1]]), np.float32(img))
    h1, h2, h3 = H[:, 0], H[:, 1], H[:, 2]
    if focal is None:
        d = h1[2] * h2[2]
        f2 = -(h1[0] * h2[0] + h1[1] * h2[1]) / d if abs(d) > 1e-4 else -1
        focal = float(np.sqrt(f2)) if .5 < f2 < 25 else 1.2
    Ki = np.diag([1 / focal, 1 / focal, 1])
    a, b, t = Ki @ h1, Ki @ h2, Ki @ h3
    w, h = np.linalg.norm(a), np.linalg.norm(b)
    if t[2] < 0:
        raise VfxError("The quad corners are not in clockwise order from top-left.")
    c = t + (a + b) / 2
    s = focal / c[2]
    w, h = w * s, h * s
    return np.float64([[-w / 2, h / 2, 0], [w / 2, h / 2, 0], [w / 2, -h / 2, 0], [-w / 2, -h / 2, 0]]), focal


def poses(Q, valid, ref, obj, focal, A):
    """Per-frame [R|t] in OpenGL camera space from tracked corners."""
    K = np.float64([[focal, 0, 0], [0, focal, 0], [0, 0, 1]])
    img = lambda i: np.float64((Q[i] - .5) * [A, 1])
    n = len(Q)
    ok, rv, tv, er = cv2.solvePnPGeneric(obj, img(ref), K, None, flags=cv2.SOLVEPNP_IPPE)
    if not ok:
        raise VfxError("Could not solve the camera for this surface.")
    r0, t0 = min(((r, t) for r, t in zip(rv, tv) if t[2, 0] > 0), key=lambda s: np.linalg.norm(cv2.projectPoints(obj, s[0], s[1], K, None)[0][:, 0] - img(ref)))
    out = np.zeros((n, 6))
    for step in (1, -1):
        r, t = r0.copy(), t0.copy()
        i = ref
        while 0 <= i < n and valid[i]:
            _, r, t = cv2.solvePnP(obj, img(i), K, None, r, t, True, cv2.SOLVEPNP_ITERATIVE)
            out[i] = np.r_[r[:, 0], t[:, 0]]
            i += step
    v = np.nonzero(valid)[0]
    if len(v) > 9:
        from scipy.signal import savgol_filter
        out[v[0]:v[-1] + 1] = savgol_filter(out[v[0]:v[-1] + 1], 9, 2, axis=0)
    res = []
    for i in range(n):
        if not valid[i]:
            res.append(None)
            continue
        M = np.eye(4)
        M[:3, :3] = np.diag([1, -1, -1]) @ cv2.Rodrigues(out[i, :3])[0]
        M[:3, 3] = out[i, 3:] * [1, -1, -1]
        res.append(M)
    return res


def build(a, ctx):
    if bool(a.text) == bool(a.logo):
        raise VfxError("Give either --text or --logo.")
    if bool(a.region) == bool(a.quad):
        raise VfxError("Give either --region x,y,w,h (surface facing the camera) or --quad (four corners of a rectangle in the scene).")
    if a.quad:
        q = quad(a.quad)
    else:
        x, y, w, h = (float(v) for v in a.region.split(","))
        q = np.float32([[x, y], [x + w, y], [x + w, y + h], [x, y + h]])
    src = open_clip(a, ctx, a.input, start=a.start, end=a.end)
    if src.m.is_image:
        raise VfxError("Tracking needs a video.")
    A = ctx.W / ctx.H
    H, valid, conf = track.track_plane(src, a.ref, q, ctx, a.rigid, a.allow_partial)
    ref = min(int(round(a.ref * ctx.fps)), src.n - 1)
    Q = track.smooth_quads(H, valid, q)
    if a.quad:
        obj, focal = solve_plane(q, A, a.focal)
    else:
        focal = a.focal or 1.2
        c = q.mean(0)
        obj = np.float64([[(u - c[0]) * A, c[1] - v, 0] for u, v in q])
    P = poses(Q, valid, ref, obj, focal, A)
    ox, oy = pair(a.offset)
    shift = np.eye(4)
    shift[:2, 3] = ox, oy
    if a.text:
        text = a.text.replace("\\n", "\n")
        shapes, asp = browser.shapes(browser.raster_text(text, a.font, a.weight, a.font_file, a.spacing)[..., 3])
        scale = a.height * (.4 + 1.08 * (text.count("\n") + 1))
        extra = dict(depth=a.depth * a.height / scale, rtl=any("\u0590" <= c <= "\u08ff" for c in text), stagger=min(.045, .8 / max(1, len(shapes))))
    else:
        logo = browser.load_logo(a.logo)
        shapes, asp = browser.shapes(logo[..., 3])
        scale = a.height
        extra = dict(depth=a.depth, texture=browser.img_uri(logo), stagger=min(.04, .5 / max(1, len(shapes))))
    n = src.n
    seq = browser.render_page("text3d", dict(poses=[None if m is None else (m @ shift).ravel().tolist() for m in P], fps=ctx.fps, focal=focal, shapes=shapes, aspect=asp, scale=scale,
                                             material=a.material, color=a.color, lift=a.lift, shadow=a.shadow, intro=a.intro, tIn=a.t_in, tOut=a.t_out, **extra), ctx.W, ctx.H, n)
    vis = track.visibility(valid, ctx.fps)
    mt = FrameSource(a.matte, ctx.W, ctx.H, ctx.fps, start=a.start, fit=ctx.fit, focus=ctx.focus) if a.matte else None

    def frame(i):
        i = min(i, n - 1)
        bg, fg = src.get(i), seq.get(i)
        if vis[i] <= 0:
            return bg
        o = bg
        if a.material == "neon" and a.text:
            pm = fg[..., :3].astype(np.float32) * (fg[..., 3:] / 255.)
            glow = sum(cv2.GaussianBlur(pm, (0, 0), s * ctx.k) * w for s, w in ((10, .8), (36, .7)))
            o = np.clip(bg + glow * vis[i], 0, 255).astype(np.uint8)
        o = browser.over(o, fg, vis[i])
        front = mt.get(i)[..., :1] / 255. if mt else ai.matte(bg)[..., None] if a.subject_in_front else None
        return o if front is None else (o * (1 - front) + bg * front).astype(np.uint8)

    au = None if a.no_audio or not src.m.has_audio else audio.load(a.input, a.start, src.duration)
    return Clip(n / ctx.fps, frame, au, focus=a.t_in + 1.0, sidecar=dict(track_confidence=round(conf, 3), focal=round(float(focal), 3)))
