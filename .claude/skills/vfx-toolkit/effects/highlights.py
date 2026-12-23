"""Automatic highlight selection: ranked moments, contact sheet and an optional montage."""
import json
import cv2
import numpy as np
from pathlib import Path
from vfxlib import audio, score
from vfxlib.core import _unique, SR, Clip, FrameSource, VfxError, log, open_clip, probe

NAME, HELP = "highlights", "find the strongest moments in raw footage"


def add_args(p):
    p.add_argument("--input", required=True, nargs="+")
    p.add_argument("--mode", default="balanced", choices=list(score.WEIGHTS))
    p.add_argument("--count", type=int, default=8)
    p.add_argument("--length", type=float, default=2.0, help="seconds per moment")
    p.add_argument("--per-clip", type=int, help="at most this many from one file")
    p.add_argument("--order", default="score", choices=["score", "time"])


def first(a):
    return a.input[0]


def build(a, ctx):
    feats = [score.analyze(p, ctx.cache) for p in a.input]
    if max(float(f["duration"]) for f in feats) < a.length:
        raise VfxError(f"No clip is as long as --length {a.length}s.")
    hl = score.best_windows(feats, a.mode, a.length, a.count, per_clip=a.per_clip)
    if len(hl) < a.count:
        ctx.note(f"Only {len(hl)} separate moments of {a.length}s without a cut were found ({a.count} asked).")
    for h in hl:
        h["file"] = a.input[h["clip"]]
        if ctx.preview:
            log(f"  {h['score']:.2f}  {Path(h['file']).name}  {h['start']:.2f}s  " + " ".join(f"{k}={v}" for k, v in h["why"].items()))
    if a.order == "time":
        hl.sort(key=lambda h: (h["clip"], h["start"]))
    f = _unique(Path(a.out_dir), f"{a.name or Path(a.input[0]).stem[:40]}_highlights", ".json")
    if ctx.preview:
        f.write_text(json.dumps(dict(mode=a.mode, note="Scores measure sharpness, exposure, motion, steadiness, colour and sound. They do not know who or what is in the shot.", highlights=hl), indent=2, ensure_ascii=False))
        log(f"LIST    {f}")
    k = int(round(a.length * ctx.fps))
    srcs = [open_clip(a, ctx, h["file"], start=h["start"], end=h["start"] + a.length + .1) for h in hl]
    au = np.zeros((int(len(hl) * k / ctx.fps * SR), 2), np.float32)
    for j, h in enumerate(hl):
        audio.add(au, audio.fade(audio.load(h["file"], h["start"], k / ctx.fps), .02, .03), j * k / ctx.fps)
    return Clip(len(hl) * k / ctx.fps, lambda i: srcs[min(i // k, len(hl) - 1)].get(i % k), au, focus=0, sidecar=dict(highlights=hl))
