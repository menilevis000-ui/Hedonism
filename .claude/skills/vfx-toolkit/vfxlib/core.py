"""Shared plumbing: probing, frame reading, encoding, previews and output safety."""
from __future__ import annotations
import hashlib, json, math, os, re, shutil, subprocess, sys, time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
SR = 48000


class VfxError(Exception):
    """A problem the user must know about. Printed as is, never papered over."""


class MissingDependency(VfxError):
    pass


class Unsupported(VfxError):
    """The requested effect cannot be done honestly with this footage."""


def log(*a):
    print("[vfx]", *a, flush=True)


def run(cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, **kw)
    if r.returncode:
        err = r.stderr.decode(errors="replace") if isinstance(r.stderr, bytes) else r.stderr
        raise VfxError(f"{Path(str(cmd[0])).name} failed:\n{err.strip()[-1800:]}")
    return r


def need(binary, hint):
    if not shutil.which(binary):
        raise MissingDependency(f"{binary} is not installed. {hint}")


# ---------------------------------------------------------------- probing
@dataclass
class Media:
    path: Path
    width: int = 0
    height: int = 0
    fps: float = 0.0
    duration: float = 0.0
    has_audio: bool = False
    has_video: bool = True
    transfer: str = ""
    is_image: bool = False

    @property
    def hdr(self):
        return self.transfer in ("smpte2084", "arib-std-b67")


def probe(path) -> Media:
    p = Path(path).expanduser()
    if not p.is_file():
        raise VfxError(f"File not found: {p}")
    need("ffprobe", "Install FFmpeg 5 or newer.")
    d = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", p]).stdout)
    v = next((s for s in d["streams"] if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")), None)
    m = Media(p, has_audio=any(s["codec_type"] == "audio" for s in d["streams"]), has_video=v is not None)
    m.is_image = p.suffix.lower() in IMAGE_EXT
    if v:
        m.width, m.height = int(v["width"]), int(v["height"])
        rot = next((abs(int(float(x["rotation"]))) for x in v.get("side_data_list", []) if "rotation" in x), 0)
        if rot in (90, 270):
            m.width, m.height = m.height, m.width
        for k in ("avg_frame_rate", "r_frame_rate"):
            a, _, b = v.get(k, "0/1").partition("/")
            if float(b or 1) and float(a):
                m.fps = float(a) / float(b or 1)
                break
        m.transfer = v.get("color_transfer", "")
    m.duration = 0.0 if m.is_image else float(d["format"].get("duration") or (v or {}).get("duration") or 0)
    return m


# ---------------------------------------------------------------- context
QUALITY = {  # crf x264, crf x265, preset, audio bitrate
    "draft": (27, 30, "ultrafast", "128k"),
    "standard": (20, 23, "medium", "192k"),
    "high": (17, 20, "slow", "320k"),
    "master": (13, 16, "slow", "320k"),
}


@dataclass
class Ctx:
    W: int
    H: int
    fps: float
    quality: str = "high"
    codec: str = "h264"
    preview: bool = False
    fit: str = "crop"
    focus: tuple = (0.5, 0.5)
    seed: int = 7
    cache: Path = Path(".")
    notes: list = field(default_factory=list)

    @property
    def k(self):
        """Pixel scale relative to a 1920-high frame, so looks match at every size."""
        return self.H / 1920

    def note(self, s):
        if s not in self.notes:
            self.notes.append(s)
            log("note:", s)


@dataclass
class Clip:
    """What an effect returns: random-access frames plus optional audio."""
    duration: float
    frame: Callable[[int], np.ndarray]          # index -> BGR or BGRA uint8
    audio: Optional[np.ndarray] = None          # (n, 2) float32 at 48 kHz
    focus: float = 0.0                          # most telling moment, centre of the preview
    alpha: bool = False
    loudness: Optional[float] = None            # target LUFS, or None to leave levels alone
    sidecar: dict = field(default_factory=dict)  # extra JSON written next to the render


# ---------------------------------------------------------------- reading
class FrameSource:
    """Random access to a video or still, conformed to size and frame rate through FFmpeg.

    Sequential reads are streamed; jumping backwards or far ahead reseeks."""

    def __init__(self, path, W, H, fps, start=0.0, end=None, fit="crop", focus=(0.5, 0.5), vf_extra="", ctx: Ctx = None):
        self.m = path if isinstance(path, Media) else probe(path)
        if not self.m.has_video:
            raise VfxError(f"{self.m.path.name} has no video stream.")
        self.W, self.H, self.fps, self.start = W, H, fps, float(start or 0)
        full = self.m.duration
        self.duration = math.inf if self.m.is_image else max(0.0, min(full, end if end else full) - self.start)
        if self.duration <= 0:
            raise VfxError(f"Nothing to read from {self.m.path.name}: start {self.start:.2f}s is past its end ({full:.2f}s).")
        self.n = 10 ** 9 if self.m.is_image else max(1, int(self.duration * fps + 1e-6))
        self.fit, self.focus, self.extra = fit, focus, vf_extra
        self.proc, self.pos, self.cache, self.last = None, 0, {}, None
        if self.m.hdr and ctx:
            ctx.note(f"{self.m.path.name} is HDR ({self.m.transfer}); it is tone-mapped to SDR BT.709.")

    def _vf(self):
        W, H, (fx, fy) = self.W, self.H, self.focus
        f = []
        if self.m.hdr:
            f.append("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p")
        if not self.m.is_image:
            f.append(f"fps={self.fps}")
        cover = f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H}:(iw-{W})*{fx}:(ih-{H})*{fy}"
        if self.fit == "pad":
            f.append(f"scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black")
        elif self.fit == "blur":
            f.append(f"split[a][b];[a]{cover},gblur=sigma={max(6, H // 45)},eq=brightness=-0.12[bg];"
                     f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2")
        else:
            f.append(cover)
        if self.extra:
            f.append(self.extra)
        f.append("format=bgr24")
        return ",".join(f)

    def _open(self, i):
        self.close()
        cmd = ["ffmpeg", "-v", "error", "-nostdin"]
        if not self.m.is_image:
            cmd += ["-ss", f"{self.start + i / self.fps:.6f}"]
        cmd += ["-i", str(self.m.path), "-an", "-sn", "-vf", self._vf(), "-f", "rawvideo", "-"]
        if self.m.is_image:
            cmd[-3:-3] = ["-frames:v", "1"]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=self.W * self.H * 3)
        self.pos = i

    def get(self, i) -> np.ndarray:
        if self.m.is_image:
            i = 0
        i = int(min(max(i, 0), self.n - 1))
        if i in self.cache:
            return self.cache[i]
        if self.proc is None or i < self.pos or i > self.pos + 90:
            self._open(i)
        size, fr = self.W * self.H * 3, None
        while self.pos <= i:
            buf = self.proc.stdout.read(size)
            if len(buf) < size:                       # container duration ran past the last frame
                if self.last is None:
                    raise VfxError(f"Could not decode {self.m.path.name} at {self.start + i / self.fps:.2f}s.")
                fr = self.last
                self.pos = i + 1
                self.n = max(1, min(self.n, i))
                break
            fr = np.frombuffer(buf, np.uint8).reshape(self.H, self.W, 3)
            self.pos += 1
            self._keep(self.pos - 1, fr)
        return fr

    def _keep(self, i, fr):
        self.last = fr
        self.cache[i] = fr
        while len(self.cache) > 6:
            self.cache.pop(next(iter(self.cache)))

    def at(self, t):
        return self.get(int(round(t * self.fps)))

    def close(self):
        if self.proc:
            self.proc.kill()
            self.proc.stdout.close()
            self.proc.wait()
            self.proc = None


# ---------------------------------------------------------------- writing
def encode(path: Path, ctx: Ctx, clip: Clip, i0: int, i1: int):
    """Encode frames [i0, i1) with matching audio."""
    from . import audio as A
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise VfxError(f"Refusing to overwrite {path}")
    tmp = path.with_name("." + path.name + ".part" + path.suffix)
    wav = None
    crf4, crf5, preset, abr = QUALITY[ctx.quality]
    cmd = ["ffmpeg", "-y", "-v", "error", "-nostdin", "-f", "rawvideo", "-pix_fmt", "bgra" if clip.alpha else "bgr24",
           "-s", f"{ctx.W}x{ctx.H}", "-r", f"{ctx.fps}", "-i", "-"]
    if clip.audio is not None and len(clip.audio):
        seg = clip.audio[int(i0 / ctx.fps * SR):int(i1 / ctx.fps * SR)]
        wav = tmp.with_suffix(".wav")
        A.write(wav, A.master(seg, clip.loudness) if clip.loudness is not None else seg)
        cmd += ["-i", wav, "-c:a", "pcm_s16le" if ctx.codec == "prores" or clip.alpha else "aac"]
        if not (ctx.codec == "prores" or clip.alpha):
            cmd += ["-b:a", abr]
    tag = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
    if clip.alpha:
        cmd += ["-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-vendor", "apl0"]
    elif ctx.codec == "prores":
        cmd += ["-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le", "-vendor", "apl0"]
    elif ctx.codec == "hevc":
        cmd += ["-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx265", "-crf", crf5, "-preset", preset, "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1", "-x265-params", "log-level=error"]
    else:
        cmd += ["-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-crf", crf4, "-preset", preset, "-pix_fmt", "yuv420p", "-profile:v", "high"]
    cmd += tag + (["-movflags", "+faststart"] if path.suffix in (".mp4", ".mov") else []) + [tmp]
    err = open(tmp.with_suffix(".log"), "w+b")
    p = subprocess.Popen([str(c) for c in cmd], stdin=subprocess.PIPE, stderr=err)
    t0 = last = time.time()
    try:
        for i in range(i0, i1):
            f = clip.frame(i)
            if f.shape[:2] != (ctx.H, ctx.W):
                raise VfxError(f"internal: frame {i} is {f.shape[1]}x{f.shape[0]}, expected {ctx.W}x{ctx.H}")
            p.stdin.write(np.ascontiguousarray(f).tobytes())
            if time.time() - last > 15:
                last = time.time()
                done = i - i0 + 1
                log(f"  {done}/{i1 - i0} frames, about {(last - t0) / done * (i1 - i0 - done):.0f}s left")
        p.stdin.close()
        p.wait()
    except BrokenPipeError:
        p.wait()
    except BaseException:
        p.kill()
        tmp.unlink(missing_ok=True)
        raise
    finally:
        err.seek(0)
        msg = err.read().decode(errors="replace")
        err.close()
        tmp.with_suffix(".log").unlink(missing_ok=True)
        if wav:
            wav.unlink(missing_ok=True)
    if p.returncode:
        tmp.unlink(missing_ok=True)
        raise VfxError(f"FFmpeg could not encode the result:\n{msg[-1500:]}")
    os.replace(tmp, path)
    check = probe(path)
    want = (i1 - i0) / ctx.fps
    if (check.width, check.height) != (ctx.W, ctx.H) or abs(check.duration - want) > max(0.15, 3 / ctx.fps):
        raise VfxError(f"Output check failed: got {check.width}x{check.height}, {check.duration:.2f}s; expected {ctx.W}x{ctx.H}, {want:.2f}s.")


def contact_sheet(path, clip: Clip, ctx: Ctx, times, cols=4):
    import cv2
    w = 270
    h = int(w * ctx.H / ctx.W)
    cells = []
    for t in times:
        f = clip.frame(int(min(max(t, 0), clip.duration - 1 / ctx.fps) * ctx.fps))
        if f.shape[2] == 4:
            a = f[..., 3:].astype(np.float32) / 255
            y, x = np.mgrid[0:f.shape[0], 0:f.shape[1]] // max(8, ctx.H // 60)
            f = (f[..., :3] * a + (70 + 30 * ((x + y) % 2))[..., None] * (1 - a)).astype(np.uint8)
        c = cv2.resize(f, (w, h), interpolation=cv2.INTER_AREA)
        cv2.putText(c, f"{t:.2f}s", (8, 24), 0, 0.6, (0, 0, 0), 4, cv2.LINE_AA)
        cv2.putText(c, f"{t:.2f}s", (8, 24), 0, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
        cells.append(c)
    while len(cells) % cols:
        cells.append(np.zeros((h, w, 3), np.uint8))
    cv2.imwrite(str(path), np.vstack([np.hstack(cells[i:i + cols]) for i in range(0, len(cells), cols)]))


# ---------------------------------------------------------------- arguments
def parse_size(s):
    named = {"reel": (1080, 1920), "story": (1080, 1920), "4k": (2160, 3840), "720p": (720, 1280), "square": (1080, 1080), "portrait": (1080, 1350), "landscape": (1920, 1080)}
    if s in named:
        return named[s]
    m = re.fullmatch(r"(\d+)x(\d+)", s)
    if not m:
        raise VfxError(f"--size must be WIDTHxHEIGHT or one of {', '.join(named)}; got {s}")
    w, h = int(m[1]), int(m[2])
    return w - w % 2, h - h % 2


def pair(s):
    try:
        a, b = (float(x) for x in s.split(","))
        return a, b
    except ValueError:
        raise VfxError(f"Expected x,y but got '{s}'")


def quad(s):
    """'x,y x,y x,y x,y' (top-left, top-right, bottom-right, bottom-left), normalised 0-1."""
    p = [pair(x) for x in s.split()]
    if len(p) != 4:
        raise VfxError("A quad needs 4 points: 'x,y x,y x,y x,y' clockwise from top-left, 0-1.")
    return np.float32(p)


def color(s):
    s = s.lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", s):
        raise VfxError(f"Colours are hex like #ff5a2c; got {s}")
    return np.float32([int(s[4:6], 16), int(s[2:4], 16), int(s[:2], 16)])  # BGR


def add_common(p):
    g = p.add_argument_group("output")
    g.add_argument("--size", default="reel", help="WIDTHxHEIGHT, or reel (1080x1920, default), 4k, 720p, square, portrait, landscape")
    g.add_argument("--fps", default="source", help="frame rate, or 'source' (default)")
    g.add_argument("--quality", default="high", choices=list(QUALITY))
    g.add_argument("--codec", default="h264", choices=["h264", "hevc", "prores"])
    g.add_argument("--fit", default="crop", choices=["crop", "pad", "blur"], help="how other aspect ratios fill the frame")
    g.add_argument("--focus", default="0.5,0.5", help="crop centre x,y (0-1)")
    g.add_argument("--out-dir", default="vfx-output")
    g.add_argument("--name", help="output base name (default: from the input)")
    g.add_argument("--final", action="store_true", help="full-quality render; without it only a short preview is made")
    g.add_argument("--preview-seconds", type=float, default=3.0)
    g.add_argument("--seed", type=int, default=7)
    g.add_argument("--config", help="JSON file with any of these options; the command line wins")


def smooth(a, b, x):
    x = np.clip((x - a) / max(b - a, 1e-9), 0, 1)
    return x * x * (3 - 2 * x)


def ease(x):
    x = np.clip(x, 0, 1)
    return x * x * x * (x * (6 * x - 15) + 10)


# ---------------------------------------------------------------- driver
def _files_in(args):
    out = []
    for v in vars(args).values():
        for x in v if isinstance(v, list) else [v]:
            if isinstance(x, str) and 0 < len(x) < 1000 and "\n" not in x:
                try:
                    if Path(x).is_file():
                        out.append(Path(x))
                except OSError:
                    pass
    return out


def _unique(d: Path, stem, suffix):
    for v in range(1, 1000):
        p = d / f"{stem}_v{v:02d}{suffix}"
        if not p.exists():
            return p
    raise VfxError("Too many versions in " + str(d))


def execute(effect, build, args, first_input):
    """Preview first, then (with --final) the full render. Inputs are only ever read."""
    need("ffmpeg", "Install FFmpeg 5 or newer (apt install ffmpeg / brew install ffmpeg).")
    W, H = parse_size(args.size)
    src_fps = 0.0
    if first_input:
        m = probe(first_input)
        src_fps = 0 if m.is_image else m.fps
    fps = round(src_fps, 3) if args.fps == "source" and src_fps else (30.0 if args.fps == "source" else float(args.fps))
    fps = min(fps, 120.0) or 30.0
    out = Path(args.out_dir)
    (out / ".cache").mkdir(parents=True, exist_ok=True)
    files = _files_in(args)
    before = {f: (f.stat().st_size, f.stat().st_mtime_ns) for f in files}
    stem = re.sub(r"[^\w-]+", "-", args.name or f"{Path(first_input or getattr(args, 'logo', None) or 'untitled').stem[:40]}_{effect}").strip("-")
    params = {k: v for k, v in vars(args).items() if k not in ("final", "func", "cmd", "config", "out_dir", "name", "quality", "codec") and not callable(v)}
    digest = hashlib.sha256(json.dumps([effect, params, sorted([str(f), *map(str, before[f])] for f in files)], sort_keys=True, default=str).encode()).hexdigest()[:12]
    common = dict(fps=fps, fit=args.fit, focus=pair(args.focus), seed=args.seed, cache=out / ".cache")

    mark = out / ".cache" / f"preview-{digest}.json"
    known = json.loads(mark.read_text()) if mark.exists() else None
    if not (args.final and known and Path(known["preview"]).exists()):
        s = 0.5 if max(W, H) <= 1920 else 960 / max(W, H)
        pc = Ctx(W=int(W * s) // 2 * 2, H=int(H * s) // 2 * 2, quality="draft", codec="h264", preview=True, **common)
        t = time.time()
        clip = build(args, pc)
        n = max(1, int(round(clip.duration * fps)))
        ln = min(n, int(max(0.5, args.preview_seconds) * fps))
        i0 = int(np.clip(clip.focus * fps - ln / 2, 0, n - ln))
        pv = _unique(out, stem + "_preview", ".mov" if clip.alpha else ".mp4")
        encode(pv, pc, clip, i0, i0 + ln)
        sheet = pv.with_suffix(".png")
        contact_sheet(sheet, clip, pc, np.linspace(0, clip.duration - 1 / fps, 8))
        mark.write_text(json.dumps({"preview": str(pv)}))
        log(f"PREVIEW {pv} ({ln / fps:.1f}s of {clip.duration:.1f}s, {pc.W}x{pc.H}, {time.time() - t:.0f}s to make)")
        log(f"SHEET   {sheet} (8 frames across the whole result)")
        if not args.final:
            est = (time.time() - t)
            log("Look at the preview and the sheet, then run the same command with --final.")
            _check(before)
            return pv
    fc = Ctx(W=W, H=H, quality=args.quality, codec=args.codec, **common)
    t = time.time()
    clip = build(args, fc)
    n = max(1, int(round(clip.duration * fps)))
    dst = _unique(out, stem, ".mov" if clip.alpha or args.codec == "prores" else ".mp4")
    encode(dst, fc, clip, 0, n)
    dst.with_suffix(".json").write_text(json.dumps({
        "effect": effect, "output": dst.name, "size": [W, H], "fps": fps, "duration": round(n / fps, 3), "codec": "prores4444" if clip.alpha else args.codec,
        "quality": args.quality, "inputs": [str(f) for f in files], "params": params, "notes": fc.notes, **clip.sidecar}, indent=2, ensure_ascii=False, default=str))
    _check(before)
    log(f"FINAL   {dst} ({n / fps:.2f}s, {W}x{H}, {fps:g} fps, {dst.stat().st_size / 1e6:.1f} MB, {time.time() - t:.0f}s to render)")
    return dst


def _check(before):
    for f, (size, mt) in before.items():
        s = f.stat()
        if (s.st_size, s.st_mtime_ns) != (size, mt):
            raise VfxError(f"Source file {f} changed during the render. This tool never writes to sources; check what else touched it.")


def open_clip(args, ctx, path, **kw):
    kw.setdefault("fit", ctx.fit)
    kw.setdefault("focus", ctx.focus)
    return FrameSource(path, ctx.W, ctx.H, kw.pop("fps", ctx.fps), ctx=ctx, **kw)
