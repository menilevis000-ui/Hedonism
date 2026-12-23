#!/usr/bin/env python3
"""התקנה ובדיקה של הכלים. אינו נוגע בשום סרטון."""
import argparse, os, shutil, subprocess, sys
from pathlib import Path
os.environ["VKIT_NOEXEC"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import vlib as v

PKGS = ["numpy>=2,<3", "opencv-contrib-python-headless>=4.10,<6", "onnxruntime>=1.20,<2", "sherpa-onnx>=1.10,<3", "indexed_bzip2>=1.6,<3"]
THREE, OPENTYPE = "0.188.0", "1.3.4"
FILTERS = ("ass xfade perspective lut3d minterpolate chromakey despill vidstabdetect vidstabtransform zscale tonemap loudnorm "
           "sidechaincompress afftdn colortemperature colorbalance vibrance exposure silencedetect").split()


def build_parser():
    ap = argparse.ArgumentParser(description="התקנה ובדיקה של כלי העריכה", formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    ap.add_argument("--check", action="store_true", help="בדיקה בלבד, בלי להתקין")
    ap.add_argument("--models", action="store_true", help="הורדה מראש של מודלי הבינה המלאכותית הקטנים (אחרת הם יורדים בשימוש הראשון)")
    ap.add_argument("--whisper", choices=["tiny", "base", "small", "medium", "turbo"], help="הורדה מראש של מודל תמלול")
    return ap


def out(*c, **k):
    try:
        return subprocess.run(c, capture_output=True, text=True, timeout=90, **k)
    except (OSError, subprocess.TimeoutExpired):
        return None


def status():
    r = []
    f = out("ffmpeg", "-hide_banner", "-filters")
    have = {l.split()[1] for l in f.stdout.splitlines() if len(l.split()) > 2} if f else set()
    miss = [x for x in FILTERS if x not in have]
    r.append(("ffmpeg", bool(f) and not miss, "חסר" if not f else "חסרים פילטרים: " + ", ".join(miss) if miss else "תקין"))
    p = out(str(v.VENV_PY), "-c", "import cv2,numpy,onnxruntime,sherpa_onnx,indexed_bzip2;cv2.TrackerCSRT_create;cv2.FaceDetectorYN;print(cv2.__version__)") if v.VENV_PY.exists() else None
    r.append(("ספריות פייתון", bool(p) and p.returncode == 0, "תקין" if p and p.returncode == 0 else "לא הותקנו"))
    r.append(("three.js", all((v.CACHE / "node/node_modules" / p).exists() for p in ("three/build/three.module.js", "opentype.js/dist/opentype.module.js")), "תלת-ממד"))
    root = out("npm", "root", "-g")
    n = out("node", "-e", "const p=require('playwright').chromium.executablePath();process.exit(require('fs').existsSync(p)?0:1)",
            env=dict(os.environ, NODE_PATH=root.stdout.strip() if root else ""))
    r.append(("Node + Playwright + Chromium", bool(n) and n.returncode == 0, "תלת-ממד"))
    r.append(("גופנים עבריים", (v.FONTS / "Heebo-Black.ttf").exists(), "Heebo"))
    return r


def main(a):
    if not a.check:
        if not shutil.which("ffmpeg"):
            v.die("ffmpeg חסר. התקנה: apt-get install -y ffmpeg (לינוקס), brew install ffmpeg-full (מק)")
        v.CACHE.mkdir(parents=True, exist_ok=True)
        if not status()[1][1]:
            print("מתקין ספריות פייתון...", flush=True)
            subprocess.run([sys.executable, "-m", "venv", str(v.CACHE / "venv")], check=True)
            subprocess.run([str(v.VENV_PY), "-m", "pip", "install", "-q", "--disable-pip-version-check", *PKGS], check=True)
        if not status()[2][1]:
            print("מתקין three.js...", flush=True)
            (v.CACHE / "node").mkdir(exist_ok=True)
            subprocess.run(["npm", "install", "--silent", "--no-audit", "--no-fund", "--prefix", str(v.CACHE / "node"), f"three@{THREE}", f"opentype.js@{OPENTYPE}"], check=True)
        if a.models:
            for m in v.MODELS:
                v.model(m)
        if a.whisper:
            v.whisper(a.whisper)
    ok = True
    for n, good, d in status():
        ok &= good
        print(f"{'✓' if good else '✗'} {n}: {d}")
    print("הכול מוכן" if ok else "חסרים רכיבים. להתקנה: /video-setup")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(build_parser().parse_args()))
