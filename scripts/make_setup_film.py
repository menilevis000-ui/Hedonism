"""Cuts, retimes, grades and upscales the setup footage into renders/hedonism-setup.mp4.

Run: python3 scripts/make_setup_film.py <folder with 0437.mp4, 0438.mp4, ...>
The edit decision list is scripts/setup_edl.json. Fast shots get real motion blur by
averaging every source frame inside the shutter window.
"""
import json, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
import numpy as np

SRC = sys.argv[1]
W, H, SFPS = 720, 1280, 50
E = json.load(open("scripts/setup_edl.json"))
FPS = E["fps"]
SR = 48000

GRADE = {
    "neutral": "eq=contrast=1.03:gamma=1.08:saturation=1.12",
    "warm": "colorchannelmixer=rr=0.95:gg=0.99:bb=1.12,eq=contrast=1.03:gamma=1.12:saturation=1.10",
    "dark": "colorchannelmixer=rr=0.94:gg=0.98:bb=1.16,eq=contrast=1.02:gamma=1.28:saturation=1.05",
    "darkwarm": "colorchannelmixer=rr=0.95:gg=0.99:bb=1.12,eq=contrast=1.02:gamma=1.28:saturation=1.10",
    "yellow": "colorchannelmixer=rr=0.94:gg=0.95:bb=1.28,eq=contrast=1.03:gamma=1.14:saturation=1.05",
    "blue": "eq=contrast=1.03:gamma=1.26:saturation=1.08",
}
LOOK = "colorbalance=rs=-0.01:bs=0.02,curves=all='0/0.012 0.25/0.262 0.75/0.765 1/1'"


def render(i, s, tmp):
    a, n = s["in"], s["frames"]
    b = a + n / FPS * s["speed"]
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{a}", "-t", f"{b - a + 0.08}", "-i", f"{SRC}/{s['clip']}.mp4",
         "-an", "-pix_fmt", "yuv420p", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, W * H * 3 // 2)
    last = len(fr) - 1
    pos = np.arange(n + 1) * SFPS / FPS * s["speed"]
    assert pos[-1] <= len(fr) + 1, (s, len(fr))
    vf = f"scale=1080:1920:flags=lanczos,{GRADE[s['grade']]},{LOOK},unsharp=5:5:0.45,format=yuv420p"
    p = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{W}x{H}", "-r", str(FPS),
         "-colorspace", "bt709", "-i", "-", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
         "-g", "25", "-threads", "1", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
         f"{tmp}/{i:02d}.mp4"], stdin=subprocess.PIPE)
    for k in range(n):
        lo = int(pos[k])
        hi = max(lo + 1, int(pos[k] + (pos[k + 1] - pos[k]) * 0.6))  # ~216 degree shutter
        lo, hi = min(lo, last), min(hi, last + 1)
        f = fr[lo] if hi - lo <= 1 else fr[lo:hi].mean(0, dtype=np.float32).round().astype(np.uint8)
        p.stdin.write(f.tobytes())
    p.stdin.close()
    assert p.wait() == 0
    return n


def natural_sound(s):
    """Original sound of the shot, levelled (quiet rooms up, drill down), with click-free edges."""
    d = s["frames"] / FPS
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(s["in"]), "-t", str(d), "-i", f"{SRC}/{s['clip']}.mp4",
                          "-vn", "-af", "highpass=f=90", "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    n = round(d * SR)
    x = np.frombuffer(raw, np.float32).reshape(-1, 2)[:n]
    x = np.pad(x, ((0, n - len(x)), (0, 0))).copy()
    rms = np.sqrt((x ** 2).mean()) + 1e-6
    x *= np.clip(10 ** (-18 / 20) / rms, 0.3, 6.0)
    f = int(0.025 * SR)
    x[:f] *= np.linspace(0, 1, f)[:, None]
    x[-f:] *= np.linspace(1, 0, f)[:, None]
    return x


with tempfile.TemporaryDirectory() as tmp:
    with ThreadPoolExecutor(4) as ex:
        ns = list(ex.map(lambda x: render(*x, tmp), [(i, s) for i, s in enumerate(E["shots"])]))
    with open(f"{tmp}/l.txt", "w") as f:
        f.writelines(f"file '{tmp}/{i:02d}.mp4'\n" for i in range(len(ns)))
    np.concatenate([natural_sound(s) for s in E["shots"]]).tofile(f"{tmp}/a.raw")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{tmp}/l.txt",
                    "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", f"{tmp}/a.raw",
                    "-c:v", "copy", "-af", "alimiter=limit=0.8:level=false", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", "renders/hedonism-setup.mp4"], check=True)
print("frames", sum(ns), "seconds", sum(ns) / FPS)
