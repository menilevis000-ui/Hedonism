"""Three.js pages rendered in headless Chromium, and Remotion compositions."""
from __future__ import annotations
import base64, json, mimetypes, os, shutil, subprocess, tempfile
from pathlib import Path
import cv2
import numpy as np
from .core import ROOT, MissingDependency, VfxError, log


def data_uri(p):
    p = Path(p)
    mt = {".woff2": "font/woff2", ".woff": "font/woff", ".ttf": "font/ttf", ".otf": "font/otf"}.get(p.suffix.lower()) or mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    return f"data:{mt};base64," + base64.b64encode(p.read_bytes()).decode()


def img_uri(a):
    return "data:image/png;base64," + base64.b64encode(cv2.imencode(".png", a)[1].tobytes()).decode()


def chromium():
    c = [os.environ.get("VFX_CHROMIUM"), "/opt/pw-browsers/chromium", *(shutil.which(x) for x in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable")),
         "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
    return next((x for x in c if x and Path(x).exists()), None)


def _node():
    if not shutil.which("node"):
        raise MissingDependency("Node.js 20+ is required for the Three.js and Remotion effects.")
    if not (ROOT / "node_modules" / "three").exists():
        raise MissingDependency("The Node packages are not installed. Run: vfx.py setup")


class Sequence:
    """Frames rendered to PNG on disk; removed when the object goes away."""

    def __init__(self, dir_, pattern, n, first=0):
        self.dir, self.pattern, self.n, self.first = Path(dir_), pattern, n, first

    def get(self, i):
        p = self.dir / self.pattern.format(int(np.clip(i, self.first, self.first + self.n - 1)))
        a = cv2.imread(str(p), cv2.IMREAD_UNCHANGED)
        if a is None:
            raise VfxError(f"Missing rendered frame {p.name}")
        return a

    def __del__(self):
        shutil.rmtree(self.dir, ignore_errors=True)


def render_page(page, job, W, H, n, workers=None):
    """Render frames 0..n-1 of web/<page>.html."""
    _node()
    d = Path(tempfile.mkdtemp(prefix="vfx-three-"))
    (d / "job.json").write_text(json.dumps({**job, "W": W, "H": H, "frames": n}))
    workers = workers or max(1, min(4, (os.cpu_count() or 2) // 2, n // 8 + 1))
    log(f"three.js: {n} frames of {page} at {W}x{H}")
    env = {**os.environ, "VFX_CHROMIUM": chromium() or ""}
    r = subprocess.run(["node", str(ROOT / "web" / "render.mjs"), page, str(d), str(W), str(H), str(n), str(workers)], capture_output=True, text=True, env=env)
    if r.returncode:
        shutil.rmtree(d, ignore_errors=True)
        raise VfxError("Three.js render failed:\n" + (r.stderr or r.stdout)[-1500:])
    return Sequence(d, "{:05d}.png", n)


def raster_text(text, font="", weight=800, font_file=None, spacing=0.0, px=420):
    """Text as an alpha mask, shaped by Chromium (so Hebrew, Arabic and mixed text come out right)."""
    job = dict(text=text, font=font, weight=weight, fontFile=data_uri(font_file) if font_file else None, spacing=spacing, px=px)
    return render_page("raster", job, 64, 64, 1, workers=1).get(0)


def raster_svg(path, px=1400):
    return render_page("raster", dict(svg=data_uri(path), px=px), 64, 64, 1, workers=1).get(0)


def _corners(p, short=4.0):
    """Turn the 1-4 px steps that tracing leaves at corners into real corners; bevels need clean edges."""
    p = [np.float64(q) for q in p]
    i, left = 0, len(p) * 2
    while len(p) > 4 and left > 0 and i < len(p):
        left -= 1
        n = len(p)
        a, b, c, d = p[i - 1], p[i], p[(i + 1) % n], p[(i + 2) % n]
        if np.linalg.norm(c - b) >= short:
            i += 1
            continue
        u, v = b - a, d - c
        x = u[0] * v[1] - u[1] * v[0]
        q = (b + c) / 2
        if abs(x) > .2 * np.linalg.norm(u) * np.linalg.norm(v):
            w = c - a
            r = a + u * (w[0] * v[1] - w[1] * v[0]) / x
            if np.linalg.norm(r - q) < 2 * short:
                q = r
        p[i] = q
        del p[(i + 1) % n]
        i = max(0, i - 1)
    return p


def shapes(alpha, eps=.6, min_area=40):
    """Outlines with holes from an alpha mask: units are image heights, centred, y up."""
    h, w = alpha.shape
    m = ((cv2.GaussianBlur(alpha, (0, 0), 1.2) > 127) * 255).astype(np.uint8)
    cs, hi = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    if not cs:
        raise VfxError("No visible shape found (empty text or fully transparent logo).")
    nrm = lambda c: [[(float(x) - w / 2) / h, (h / 2 - float(y)) / h] for x, y in _corners(cv2.approxPolyDP(c, eps, True)[:, 0])]
    out = []
    for i, c in enumerate(cs):
        if hi[0][i][3] != -1 or cv2.contourArea(c) < min_area or len(c) < 8:
            continue
        holes, j = [], hi[0][i][2]
        while j != -1:
            if cv2.contourArea(cs[j]) > min_area / 2:
                holes.append(nrm(cs[j]))
            j = hi[0][j][0]
        x, y, bw, bh = cv2.boundingRect(c)
        out.append(dict(outer=nrm(c), holes=holes, x=(x + bw / 2 - w / 2) / h, y=(h / 2 - y - bh / 2) / h))
    return sorted(out, key=lambda s: s["x"]), w / h


def load_logo(path, key_bg=True):
    """Logo as BGRA, cropped to its content. Accepts PNG/WebP with alpha, SVG, or a flat background."""
    p = Path(path)
    if p.suffix.lower() == ".svg":
        a = raster_svg(p)
    else:
        a = cv2.imread(str(p), cv2.IMREAD_UNCHANGED)
        if a is None:
            raise VfxError(f"Cannot read logo {p}. Use PNG, WebP, JPG or SVG.")
        if a.dtype != np.uint8:
            a = (a / 257).astype(np.uint8)
        if a.ndim == 2:
            a = cv2.cvtColor(a, cv2.COLOR_GRAY2BGR)
        if a.shape[2] == 3 or a[..., 3].min() > 250:
            rim = np.concatenate([a[:3].reshape(-1, a.shape[2]), a[-3:].reshape(-1, a.shape[2]), a[:, :3].reshape(-1, a.shape[2]), a[:, -3:].reshape(-1, a.shape[2])])[:, :3].astype(np.float32)
            bg = np.median(rim, 0)
            if not key_bg or np.percentile(np.abs(rim - bg).max(1), 95) > 14:
                raise VfxError("The logo has no transparency and its background is not a flat colour. Supply a transparent PNG or an SVG.")
            d = np.abs(a[..., :3].astype(np.float32) - bg).max(2)
            al = np.clip((d - 10) / max(40.0, np.percentile(d, 99) * .6), 0, 1)
            col = np.where(al[..., None] > .02, (a[..., :3] - bg * (1 - al[..., None])) / np.maximum(al[..., None], .02), a[..., :3])
            a = np.dstack([np.clip(col, 0, 255), al * 255]).astype(np.uint8)
            log("logo: flat background removed")
    ys, xs = np.nonzero(a[..., 3] > 12)
    if not len(ys):
        raise VfxError("The logo is fully transparent.")
    a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    pad = max(6, int(max(a.shape[:2]) * .02))
    a = cv2.copyMakeBorder(a, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
    s = 1400 / max(a.shape[:2])
    return cv2.resize(a, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)


def render_remotion(comp, props, W, H, fps, n):
    _node()
    if not (ROOT / "node_modules" / "@remotion" / "cli").exists():
        raise MissingDependency("Remotion is not installed. Run: vfx.py setup")
    d = Path(tempfile.mkdtemp(prefix="vfx-remotion-"))
    pf = d / "props.json"
    pf.write_text(json.dumps({**props, "W": W, "H": H, "fps": fps, "frames": n}))
    out = d / "f"
    cmd = ["node", str(ROOT / "node_modules" / "@remotion" / "cli" / "remotion-cli.js"), "render", str(ROOT / "remotion" / "index.ts"), comp, str(out), "--sequence", "--image-format=png",
           f"--props={pf}", "--log=error", "--image-sequence-pattern=[frame].[ext]"]
    if chromium():
        cmd += [f"--browser-executable={chromium()}", "--chrome-mode=chrome-for-testing"]
    log(f"remotion: {n} frames of {comp} at {W}x{H}")
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    fs = sorted(out.glob("*.png"), key=lambda p: int(p.stem)) if out.exists() else []
    if r.returncode or len(fs) != n:
        shutil.rmtree(d, ignore_errors=True)
        raise VfxError(f"Remotion render failed ({len(fs)}/{n} frames):\n" + (r.stderr or r.stdout)[-1500:])
    for i, p in enumerate(fs):
        p.rename(d / f"{i:05d}.png")
    return Sequence(d, "{:05d}.png", n)


def over(bg, fg, opacity=1.0):
    """Composite straight-alpha BGRA over BGR."""
    a = fg[..., 3:].astype(np.float32) * (opacity / 255)
    return (bg * (1 - a) + fg[..., :3] * a + .5).astype(np.uint8)
