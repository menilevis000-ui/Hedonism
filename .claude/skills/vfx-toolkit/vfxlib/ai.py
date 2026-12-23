"""Optional local models. Nothing is downloaded unless `vfx.py setup --models` is run."""
from __future__ import annotations
import hashlib, urllib.request
import numpy as np
from .core import ROOT, MissingDependency, VfxError, log

MODELS = {
    "depth": dict(file="midas-v2.1-small.onnx", url="https://github.com/isl-org/MiDaS/releases/download/v2_1/model-small.onnx",
                  sha="2d8c6cb8f415229daf1eb041024208e2608c9f98e17c81cc7c6ecb449c56fd58", mb=67, licence="MIT (MiDaS)"),
    "matte": dict(file="u2netp.onnx", url="https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx",
                  sha="309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8", mb=5, licence="Apache-2.0 (U2-Net)"),
    "matte-human": dict(file="u2net_human_seg.onnx", url="https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net_human_seg.onnx",
                        sha="01eb6a29a5c4d8edb30b56adad9bb3a2a0535338e480724a213e0acfd2d1c73c", mb=176, licence="Apache-2.0 (U2-Net)"),
}
_S = {}


def path(name):
    return ROOT / "models" / MODELS[name]["file"]


def download(name):
    m, p = MODELS[name], path(name)
    if p.exists():
        return p
    p.parent.mkdir(exist_ok=True)
    log(f"downloading {m['file']} ({m['mb']} MB, {m['licence']})")
    tmp = p.with_suffix(".part")
    urllib.request.urlretrieve(m["url"], tmp)
    if hashlib.sha256(tmp.read_bytes()).hexdigest() != m["sha"]:
        tmp.unlink()
        raise VfxError(f"{m['file']}: checksum mismatch, file discarded.")
    tmp.rename(p)
    return p


def _session(name):
    if name not in _S:
        try:
            import onnxruntime as ort
        except ImportError:
            raise MissingDependency("onnxruntime is not installed. Run: vfx.py setup")
        if not path(name).exists():
            m = MODELS[name]
            raise MissingDependency(f"This needs the '{name}' model ({m['mb']} MB, {m['licence']}). Run: vfx.py setup --models {name}")
        o = ort.SessionOptions()
        o.log_severity_level = 3
        _S[name] = ort.InferenceSession(str(path(name)), o, providers=["CPUExecutionProvider"])
    return _S[name]


def _infer(name, bgr, size):
    import cv2
    x = cv2.resize(bgr, (size, size), interpolation=cv2.INTER_AREA)[..., ::-1].astype(np.float32) / 255
    x = ((x - [.485, .456, .406]) / [.229, .224, .225]).transpose(2, 0, 1)[None].astype(np.float32)
    s = _session(name)
    return np.squeeze(s.run(None, {s.get_inputs()[0].name: x})[0][:1])


def guided(guide, p, r, eps):
    """Edge-aware refinement of a low-resolution map (guided filter)."""
    import cv2
    I = guide.astype(np.float32) / 255
    b = lambda a: cv2.blur(a, (2 * r + 1, 2 * r + 1))
    mi, mp = b(I), b(p)
    a = (b(I * p) - mi * mp) / (b(I * I) - mi * mi + eps)
    return b(a) * I + b(mp - a * mi)


def matte(bgr, human=False):
    """Foreground alpha 0-1 at frame size."""
    import cv2
    m = _infer("matte-human" if human else "matte", bgr, 320)
    m = m[0] if m.ndim == 3 else m
    m = (m - m.min()) / (np.ptp(m) + 1e-6)
    h, w = bgr.shape[:2]
    m = cv2.resize(m.astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    return np.clip((guided(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), m, max(2, h // 240), 1e-3) - .08) / .84, 0, 1)


def depth(bgr):
    """Relative nearness 0 (far) to 1 (near). Monocular estimate, not metric."""
    import cv2
    d = _infer("depth", bgr, 256).astype(np.float32)
    lo, hi = np.percentile(d, [1, 99])
    h, w = bgr.shape[:2]
    d = cv2.resize(np.clip((d - lo) / (hi - lo + 1e-6), 0, 1), (w, h), interpolation=cv2.INTER_CUBIC)
    return np.clip(guided(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), d, max(4, h // 100), 1e-3), 0, 1)
