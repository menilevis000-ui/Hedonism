"""Sound design: synthesised effects placed on cues, mixed with the original audio and music."""
import numpy as np
from vfxlib import audio, score
from vfxlib.core import SR, Clip, VfxError, log, open_clip

NAME, HELP = "sound-design", "effects, music bed, ducking and loudness"


def add_args(p):
    p.add_argument("--input", required=True)
    p.add_argument("--cues", default="", help="'whoosh@1.2,impact@2.0:gain=-6,riser@4:dur=2' (the time is where the sound lands)")
    p.add_argument("--auto", action="store_true", help="place whooshes and hits on cuts and on strong picture movement")
    p.add_argument("--music")
    p.add_argument("--music-start", type=float, default=0.0)
    p.add_argument("--music-db", type=float, default=-9)
    p.add_argument("--original-db", type=float, default=0, help="level of the clip's own sound; -100 removes it")
    p.add_argument("--duck", type=float, default=0, help="lower the music by up to this many dB while the clip's own sound is loud (speech)")
    p.add_argument("--fx-db", type=float, default=-3)
    p.add_argument("--lufs", type=float, default=-14, help="final loudness; -14 suits social media, -23 broadcast")


def first(a):
    return a.input


db = lambda v: 10 ** (v / 20)


def parse(s):
    out = []
    for c in filter(None, (x.strip() for x in s.split(","))):
        try:
            head, *opt = c.split(":")
            kind, t = head.split("@")
            o = dict(x.split("=") for x in opt)
            out.append(dict(kind=kind, t=float(t), gain=float(o.pop("gain", 0)), dur=float(o.pop("dur", 0)) or None))
            if o:
                raise ValueError
        except ValueError:
            raise VfxError(f"Cannot read cue '{c}'. Example: whoosh@1.2:gain=-6:dur=0.8")
    return out


def autocues(path, ctx):
    f = score.analyze(path, ctx.cache)
    cues = [dict(kind="whoosh", t=i / score.FPS, gain=-2, dur=None) for i in np.nonzero(f["is_cut"])[0]]
    m = f["motion"]
    z = (m - np.median(m)) / (m.std() + 1e-6)
    last = -9
    for i in range(1, len(m) - 1):
        t = i / score.FPS
        if z[i] > 2 and z[i] >= z[i - 1] and z[i] >= z[i + 1] and t - last > 1.2 and all(abs(c["t"] - t) > .6 for c in cues):
            cues.append(dict(kind="impact", t=t, gain=-6, dur=None))
            last = t
    return sorted(cues, key=lambda c: c["t"])


def build(a, ctx):
    src = open_clip(a, ctx, a.input)
    if src.m.is_image:
        raise VfxError("Sound design needs a video.")
    cues = parse(a.cues) + (autocues(a.input, ctx) if a.auto else [])
    if not cues and not a.music:
        raise VfxError("Nothing to add. Give --cues, --auto (found no cuts or strong movement here) or --music.")
    D = src.duration
    late = [c for c in cues if not 0 <= c["t"] <= D]
    if late:
        raise VfxError(f"Cue outside the clip (0-{D:.2f}s): {late[0]['kind']}@{late[0]['t']}")
    own = audio.load(a.input, 0, D) * (db(a.original_db) if a.original_db > -90 else 0)
    mix = own.copy()
    if a.music:
        mu = audio.load(a.music, a.music_start, D)
        if np.abs(mu[-SR // 2:]).max() < 1e-5:
            ctx.note("The music ends before the picture.")
        mu = audio.fade(mu, .02, min(1.2, D / 4)) * db(a.music_db)
        if a.duck > 0 and src.m.has_audio:
            k = SR // 50
            e = np.sqrt(np.convolve((own.mean(1) ** 2), np.ones(k * 8) / (k * 8), "same")[::k])
            g = np.clip((20 * np.log10(e + 1e-6) + 38) / 14, 0, 1)
            for i in range(1, len(g)):
                g[i] = max(g[i], g[i - 1] * .965)
            mu *= db(-a.duck * np.interp(np.arange(len(mu)), np.arange(len(g)) * k, g))[:, None]
        mix += mu
    for j, c in enumerate(cues):
        x, lead = audio.sfx(c["kind"], c["dur"], ctx.seed + j)
        audio.add(mix, x, c["t"] - lead, db(a.fx_db + c["gain"]))
    if ctx.preview:
        log("cues: " + ", ".join(f"{c['kind']}@{c['t']:.2f}" for c in cues))
    f = cues[0]["t"] if cues else D / 2
    return Clip(src.n / ctx.fps, src.get, mix, focus=f + .5, loudness=a.lufs, sidecar=dict(cues=cues))
