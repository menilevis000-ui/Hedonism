#!/usr/bin/env python3
"""VFX toolkit. vfx.py <effect> --help lists the options; vfx.py doctor checks the machine."""
import argparse, importlib, json, os, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
PY = {"numpy": "numpy", "scipy": "scipy", "cv2": "opencv-python-headless"}


def missing():
    out = []
    for m, p in PY.items():
        try:
            importlib.import_module(m)
        except ImportError:
            out.append(p)
    return out


def doctor():
    from importlib.util import find_spec
    from vfxlib import ai, browser
    rows = []
    ff = shutil.which("ffmpeg")
    fl = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout if ff else ""
    en = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout if ff else ""
    has = lambda s, t: f" {s} " in t
    rows.append(("FFmpeg", bool(ff), "everything"))
    rows += [(f"  {n}", has(n, en), w) for n, w in (("libx264", "H.264 export"), ("libx265", "--codec hevc"), ("prores_ks", "--codec prores, transparent logos"))]
    rows += [(f"  {n}", has(n, fl), w) for n, w in (("lut3d", "grade, auto-reel"), ("loudnorm", "sound-design, auto-reel"), ("zscale", "HDR input"))]
    rows += [(p, bool(find_spec(m)), "everything") for m, p in PY.items()]
    rows.append(("onnxruntime", bool(find_spec("onnxruntime")), "automatic depth and subject mask"))
    rows += [(f"model: {k}", ai.path(k).exists(), {"depth": "bullet-time (parallax)", "matte": "bullet-time subject layer, --subject-in-front", "matte-human": "bullet-time --human"}[k]) for k in ai.MODELS]
    rows.append(("Node.js", bool(shutil.which("node")), "text-track, logo, bullet-time, titles"))
    rows.append(("  three, remotion", (ROOT / "node_modules/three").exists() and (ROOT / "node_modules/@remotion/cli").exists(), "text-track, logo, bullet-time, titles"))
    rows.append(("  Chromium", bool(browser.chromium()), "same (or: npx playwright-core install chromium)"))
    for n, ok, w in rows:
        print(f"{'ok     ' if ok else 'MISSING'} {n:<24} {w}")
    return 0 if all(ok for n, ok, _ in rows if not n.startswith("model") and n not in ("onnxruntime", "  zscale", "  libx265")) else 1


def setup(a):
    """Installs into the current Python environment and this folder only."""
    if shutil.which("ffmpeg") is None:
        print("FFmpeg is missing. Install it first: apt install ffmpeg / brew install ffmpeg / winget install ffmpeg")
        return 1
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", str(ROOT / "requirements.txt")])
    if r.returncode:
        print("pip could not install the packages. In a system-managed Python, create a virtual environment first: python3 -m venv .venv && . .venv/bin/activate")
        return 1
    if shutil.which("npm"):
        subprocess.run(["npm", "install", "--no-audit", "--no-fund", "--loglevel=error"], cwd=ROOT, check=True)
    else:
        print("npm not found: text-track, logo, bullet-time and titles stay unavailable until Node.js 20+ is installed.")
    if a.models:
        from vfxlib import ai
        for m in (list(ai.MODELS) if "all" in a.models else a.models):
            ai.download(m)
    return doctor()


def selftest():
    """Every effect on small synthetic clips, in a temporary folder."""
    import tempfile, time
    import cv2
    import numpy as np
    from concurrent.futures import ThreadPoolExecutor
    from scipy.io import wavfile
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        g = np.random.default_rng(3)
        for name, hue in (("a", 0), ("b", 90)):
            big = np.full((1100, 800, 3), 40, np.uint8)
            for _ in range(420):
                p = g.integers(0, [760, 1060])
                c = cv2.cvtColor(np.uint8([[[(hue + g.integers(0, 50)) % 180, 190, g.integers(90, 255)]]]), cv2.COLOR_HSV2BGR)[0, 0].tolist()
                cv2.rectangle(big, p.tolist(), (p + g.integers(12, 70, 2)).tolist(), c, -1)
            w = cv2.VideoWriter(str(d / f"{name}.avi"), cv2.VideoWriter_fourcc(*"MJPG"), 30, (360, 640))
            for i in range(75):
                w.write(cv2.warpAffine(big, np.float32([[.8, 0, -60 - i * .8], [0, .8, -90 - i * .4]]), (360, 640), flags=cv2.INTER_AREA))
            w.release()
        sr, x = 48000, np.zeros(48000 * 8)
        for k in range(15):
            q = np.arange(9000) / sr
            x[int(k * .5 * sr):][:9000] += np.sin(2 * np.pi * 55 * q) * np.exp(-q * 14) + g.standard_normal(9000) * np.exp(-q * 200) * .4
        wavfile.write(d / "m.wav", sr, (x / np.abs(x).max() * 26000).astype(np.int16))
        lg = np.zeros((160, 420, 4), np.uint8)
        cv2.circle(lg, (80, 80), 60, (40, 90, 255, 255), -1, cv2.LINE_AA)
        cv2.putText(lg, "LOGO", (160, 110), 0, 2.6, (255, 255, 255, 255), 14, cv2.LINE_AA)
        cv2.imwrite(str(d / "l.png"), lg)
        A, B, M, L = (str(d / f) for f in ("a.avi", "b.avi", "m.wav", "l.png"))
        # a depth map keeps bullet-time independent of the optional models
        cv2.imwrite(str(d / "d.png"), np.tile(np.linspace(0, 255, 640).astype(np.uint8)[:, None], (1, 360)))
        jobs = {
            "text-track": ["--input", A, "--text", "TEST", "--region", ".3,.3,.4,.3"],
            "logo": ["--logo", L, "--background", A, "--duration", "2", "--hold", ".8"],
            "bullet-time": ["--input", A, "--hold", "1", "--depth", str(d / "d.png"), "--no-layers"],
            "venue-transform": ["--input", A, "--wash", "#ff3020", "--beam", ".5,0,0,#ffffff", "--screen", f".3,.3 .7,.3 .7,.6 .3,.6={B}", "--at", ".3", "--duration", "1"],
            "blueprint": ["--input", A, "--draw", ".8"],
            "speed-ramp": ["--input", A, "--preset", "hero"],
            "grade": ["--input", A],
            "highlights": ["--input", A, B, "--length", "1", "--count", "2"],
            "sound-design": ["--input", A, "--cues", "whoosh@.8,impact@1.5", "--music", M],
            "beat-sync": ["--input", A, B, "--music", M, "--duration", "4"],
            "auto-reel": ["--input", A, B, "--music", M, "--duration", "6", "--title", "TEST", "--logo", L],
        }
        jobs = [(k, v) for k, v in jobs.items()] + [("mask-transition", ["--input", A, B, "--style", s, "--shape", "text:GO", "--matte", A]) for s in ("shape", "iris", "wipe", "ink", "tiles", "particles", "whip", "zoom", "matte")]

        def go(j):
            i, (cmd, v) = j
            t = time.time()
            r = subprocess.run([sys.executable, str(ROOT / "vfx.py"), cmd, *v, "--size", "360x640", "--quality", "draft", "--final", "--out-dir", str(d / f"o{i}")], capture_output=True, text=True, stdin=subprocess.DEVNULL)
            made = [p for p in (d / f"o{i}").glob("*.mp4") if "preview" not in p.name]
            ok = r.returncode == 0 and len(made) == 1
            label = cmd + (f" ({v[4]})" if cmd == "mask-transition" else "")
            print(f"{'pass' if ok else 'FAIL'}  {label:<30} {time.time() - t:4.0f}s" + ("" if ok else "\n" + (r.stderr or r.stdout)[-700:]), flush=True)
            return ok
        with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as ex:
            res = list(ex.map(go, enumerate(jobs)))
        print(f"{sum(res)} of {len(res)} passed")
        return 0 if all(res) else 1


def main():
    if missing() and (len(sys.argv) < 2 or sys.argv[1] != "setup"):
        sys.exit(f"Missing Python packages: {', '.join(missing())}\nRun: python3 {ROOT / 'vfx.py'} setup")
    ap = argparse.ArgumentParser(prog="vfx.py", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup", help="install Python and Node packages")
    s.add_argument("--models", nargs="*", default=[], choices=["depth", "matte", "matte-human", "all"])
    sub.add_parser("doctor", help="what is installed and which effects it enables")
    sub.add_parser("selftest", help="run every effect on synthetic clips (a few minutes)")
    if not missing():
        b = sub.add_parser("beats", help="print tempo and beat times of a track as JSON")
        b.add_argument("audio")
        b.add_argument("--bpm", type=float)
        i = sub.add_parser("info", help="print size, frame rate and length of files")
        i.add_argument("files", nargs="+")
        f = sub.add_parser("still", help="save one frame as PNG with a 0-1 grid, for picking coordinates")
        f.add_argument("input")
        f.add_argument("--at", type=float, default=0)
        f.add_argument("--out", required=True)
        f.add_argument("--size", default="reel")
        f.add_argument("--fit", default="crop", choices=["crop", "pad", "blur"])
        f.add_argument("--focus", default="0.5,0.5")
        from vfxlib import core
        from effects import blueprint, bullet, grade, highlights, logo, ramp, reel, sound, text3d, transition, venue
        for e in (text3d, logo, bullet, transition, venue, blueprint, ramp, reel.BeatSync, grade, highlights, sound, reel.AutoReel):
            p = sub.add_parser(e.NAME, help=e.HELP, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
            e.add_args(p)
            core.add_common(p)
            p.set_defaults(func=e)
        if "--config" in sys.argv:
            k = sys.argv.index("--config")
            cfg = json.loads(Path(sys.argv[k + 1]).read_text())
            pp = sub.choices.get(sys.argv[1])
            known = {o.dest: o for o in pp._actions}
            for o in pp._actions:
                for s_ in o.option_strings:
                    known[s_.lstrip("-").replace("-", "_")] = o
            vals = {}
            for q, v in cfg.items():
                o = known.get(q.lstrip("-").replace("-", "_"))
                if o is None:
                    sys.exit(f"--config: unknown option '{q}' for {sys.argv[1]}")
                o.required = False
                vals[o.dest] = v
            pp.set_defaults(**vals)
    a = ap.parse_args()
    if a.cmd == "setup":
        return setup(a)
    if a.cmd == "doctor":
        return doctor()
    if a.cmd == "selftest":
        return selftest()
    try:
        if a.cmd == "beats":
            from vfxlib import audio
            print(json.dumps(audio.beats(audio.load(a.audio), a.bpm)))
        elif a.cmd == "info":
            for f in a.files:
                m = core.probe(f)
                print(f"{f}: {m.width}x{m.height}, {m.fps:.3f} fps, {m.duration:.2f}s, audio {'yes' if m.has_audio else 'no'}{', HDR' if m.hdr else ''}")
        elif a.cmd == "still":
            import cv2
            if Path(a.out).exists():
                raise core.VfxError(f"Refusing to overwrite {a.out}")
            W, H = core.parse_size(a.size)
            im = core.FrameSource(a.input, W, H, 30, start=a.at, fit=a.fit, focus=core.pair(a.focus)).get(0).copy()
            for t in range(1, 10):
                for p, q in (((W * t // 10, 0), (W * t // 10, H)), ((0, H * t // 10), (W, H * t // 10))):
                    cv2.line(im, p, q, (255, 255, 255) if t == 5 else (0, 255, 255), max(1, W // 900), cv2.LINE_AA)
                for p in ((W * t // 10 + 4, 26), (4, H * t // 10 - 6)):
                    cv2.putText(im, f".{t}", p, 0, W / 1500, (0, 0, 0), 5, cv2.LINE_AA)
                    cv2.putText(im, f".{t}", p, 0, W / 1500, (0, 255, 255), 2, cv2.LINE_AA)
            Path(a.out).parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(a.out, im)
            print(a.out)
        else:
            core.execute(a.func.NAME, a.func.build, a, a.func.first(a))
    except core.VfxError as e:
        kind = {"MissingDependency": "MISSING DEPENDENCY", "Unsupported": "NOT SUPPORTED FOR THIS FOOTAGE"}.get(type(e).__name__, "ERROR")
        print(f"[vfx] {kind}: {e}", file=sys.stderr)
        return {"MISSING DEPENDENCY": 3, "ERROR": 2}.get(kind, 4)
    return 0


if __name__ == "__main__":
    sys.exit(main())
