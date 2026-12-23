#!/usr/bin/env python3
"""בונה כל סצנת תלת-ממד ומהדר את השיידרים שלה, בלי לרנדר אף פריים."""
import json, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
LIB = Path(__file__).resolve().parents[1] / "skills/video-setup/lib"
D = Path(tempfile.mkdtemp())
(D / "l.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path d="M10 10H90V90H10Z M30 30V70H70V30Z" fill="#f05"/><circle cx="50" cy="50" r="9" fill="none" stroke="#0af" stroke-width="3"/></svg>')
import base64
(D / "l.png").write_bytes(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="))
B = dict(width=320, height=568, fps=30, duration=3, transparent=True, bg=None, color="#8B5CF6", accent="#FF2D75", depth=.3, exit=True, speed=1, files={}, material="metal")
c = [dict(kind="text", text="שלום World 2026!\nHEDONISM", motion=m) for m in ("letters", "spin", "flip", "zoom", "rise", "slam", "orbit")]
c += [dict(kind="text", text="אב", motion="spin", material=m) for m in ("gold", "chrome", "plastic", "matte", "glass", "neon", "wire")]
c += [dict(kind="objects", shape=s, motion="float", count=3) for s in ("cube", "sphere", "torus", "knot", "diamond", "ring", "pyramid")]
c += [dict(kind="objects", shape="cube", motion=m, count=n) for m, n in (("orbit", 1), ("rain", 40), ("explode", 40), ("tunnel", 1))]
c += [dict(kind="logo", svg=s, original=o, motion="spin", files={"logo": str(D / f)}) for s, o, f in ((True, False, "l.svg"), (True, True, "l.svg"), (False, False, "l.png"))]
c += [dict(kind="card", motion=m, aspect=1.78, frameCount=1, files={"f0": str(D / "l.png")}) for m in ("float", "spin", "tilt", "push")]
env = dict(os.environ, NODE_PATH=subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip())


def run(k):
    p = D / f"{k}.json"; p.write_text(json.dumps({**B, **c[k]}))
    return subprocess.run(["node", str(LIB / "web/render3d.cjs"), str(p), "--check"], capture_output=True, text=True, env=env, timeout=150)


bad = 0
with ThreadPoolExecutor(3) as ex:
    for k, r in enumerate(ex.map(run, range(len(c)))):
        if r.returncode:
            bad += 1; print("✗", c[k], r.stderr[-500:])
        elif k == 0:
            print(r.stdout.strip())
print(f"{len(c) - bad} סצנות תקינות, {bad} נכשלו"); sys.exit(bool(bad))
