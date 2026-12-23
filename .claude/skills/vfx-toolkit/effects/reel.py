"""Beat-synchronised cutting and the full automatic reel. Both run from an editable plan (JSON)."""
import json
import cv2
import numpy as np
from pathlib import Path
from types import SimpleNamespace
from vfxlib import audio, browser, score
from vfxlib.core import _unique, SR, Clip, FrameSource, VfxError, color, ease, log, probe
from . import grade, logo as logofx
from .ramp import Retimer
from .transition import STYLES, Mixer

CUTS = ["cut", "flash", "whip", "zoom", "iris", "wipe", "ink", "tiles", "particles"]


def common(p):
    p.add_argument("--input", nargs="+", help="clips (and photos)")
    p.add_argument("--music", help="track that sets the cutting rhythm and plays in the result")
    p.add_argument("--music-start", type=float, default=0.0)
    p.add_argument("--bpm", type=float, help="set the tempo by hand")
    p.add_argument("--every", default="2", help="beats per shot; a pattern such as 4,2,2,1,1 repeats")
    p.add_argument("--duration", type=float, default=15.0)
    p.add_argument("--order", default="best", choices=["best", "given"], help="best = strongest moments first and last; given = keep the file order")
    p.add_argument("--mode", default="balanced", choices=list(score.WEIGHTS))
    p.add_argument("--punch", type=float, default=0.05, help="zoom pulse on each cut (0 = off)")
    p.add_argument("--clip-db", type=float, default=-100, help="level of the clips' own sound under the music")


class BeatSync:
    NAME, HELP = "beat-sync", "cut clips to the beat of a track"

    @staticmethod
    def add_args(p):
        common(p)
        p.add_argument("--transition", default="cut", choices=CUTS)
        p.add_argument("--plan", help="render an edited plan JSON instead of planning again")

    first = staticmethod(lambda a: (a.input or [None])[0] or json.loads(Path(a.plan).read_text())["shots"][0]["file"])

    @staticmethod
    def build(a, ctx):
        if not a.plan and not a.music:
            raise VfxError("beat-sync needs --music.")
        return assemble(a, ctx, load(a, ctx, lambda: plan(a, ctx)))


class AutoReel:
    NAME, HELP = "auto-reel", "finished reel from raw clips: select, cut, grade, title, logo, sound"

    @staticmethod
    def add_args(p):
        common(p)
        p.add_argument("--plan", help="render an edited plan JSON instead of planning again")
        p.add_argument("--title", default="", help="opening text")
        p.add_argument("--caption", action="append", default=[], metavar="'START-END=TEXT'", help="extra on-screen text (repeatable)")
        p.add_argument("--logo", help="end card logo")
        p.add_argument("--logo-style", default="sweep", choices=["sweep", "draw", "assemble", "extrude"])
        p.add_argument("--tagline", default="")
        p.add_argument("--accent", default="#ff5a2c")
        p.add_argument("--end-color", default="#0b0b0f")
        p.add_argument("--look", default="teal-orange", choices=["none", *grade.LOOKS])
        p.add_argument("--transition", default="auto", choices=["auto", *CUTS])
        p.add_argument("--font-file")
        p.add_argument("--no-fx", action="store_true", help="no added sound effects")
        p.add_argument("--lufs", type=float, default=-14)

    first = BeatSync.first

    @staticmethod
    def build(a, ctx):
        return assemble(a, ctx, load(a, ctx, lambda: plan(a, ctx)))


def load(a, ctx, make):
    if a.plan:
        p = json.loads(Path(a.plan).read_text())
        for s in p["shots"]:
            if not Path(s["file"]).is_file():
                raise VfxError(f"Plan refers to a missing file: {s['file']}")
        return p
    if not a.input:
        raise VfxError("Give --input clips, or --plan.")
    p = make()
    if ctx.preview:
        f = _unique(Path(a.out_dir), f"{a.name or Path(a.input[0]).stem[:40]}_{a.cmd}_plan", ".json")     # the user may have edited the last one
        f.write_text(json.dumps(p, indent=2, ensure_ascii=False))
        log(f"PLAN    {f} (edit it and pass --plan to change shots, timing or text)")
    return p


def plan(a, ctx):
    card = min(3.2, a.duration * .28) if getattr(a, "logo", None) else 0.0
    try:
        pat = [int(x) for x in a.every.split(",")]
        assert min(pat) > 0
    except (ValueError, AssertionError):
        raise VfxError("--every is a number of beats or a pattern such as 4,2,2,1,1")
    body = a.duration - card
    if a.music:
        B = audio.beats(audio.load(a.music, a.music_start), a.bpm)
        if B["confidence"] < .3 and not a.bpm:
            raise VfxError(f"No clear beat found (confidence {B['confidence']:.0%}, guessed {B['bpm']} BPM). Give --bpm, or use music with a clearer rhythm.")
        log(f"music: {B['bpm']} BPM, confidence {B['confidence']:.0%}")
        g = np.array(B["beats"])
        d0 = next((x for x in B["downbeats"] if x < 2.5), g[0])
        g = g[g >= d0 - 1e-3]
        if len(g) < 2:
            raise VfxError("The music is too short.")
        step = float(np.median(np.diff(g)))
        while g[-1] < a.duration + step:
            g = np.append(g, g[-1] + step)
        offset = float(d0) if d0 < 2.5 else 0.0       # start the edit on a downbeat
        g = g - offset
    else:
        B, offset = None, 0.0
        g = np.arange(0, a.duration + 2, 60 / (a.bpm or 100))
    cuts, i, k = [0.0], 0, 0
    while True:
        i += pat[k % len(pat)]
        k += 1
        if i >= len(g):
            break
        if g[i] >= body - .05:
            if g[i] - body < .25 or len(cuts) < 2:
                cuts.append(float(g[i]))
            break
        cuts.append(float(g[i]))
    if len(cuts) < 2 or body - cuts[-1] > .3:
        cuts.append(float(body))
    lens = np.diff(cuts)
    vids = [p for p in a.input if not probe(p).is_image]
    pics = [p for p in a.input if probe(p).is_image]
    shots = []
    need = len(lens)
    if vids:
        feats = [score.analyze(p, ctx.cache) for p in vids]
        L = float(max(lens))
        pool = []
        for per in (max(1, int(np.ceil(need / len(vids)))), None):
            pool = score.best_windows(feats, a.mode, min(L, max(float(f["duration"]) for f in feats) - .05), need, gap=.15, per_clip=per)
            if len(pool) + len(pics) >= need:
                break
        pool = [dict(file=vids[h["clip"]], start=h["start"], score=h["score"], room=float(feats[h["clip"]]["duration"]) - h["start"]) for h in pool]
    else:
        pool = []
    pool += [dict(file=p, start=0.0, score=.5, room=1e9) for p in pics]
    if not pool:
        raise VfxError("No usable moments in the footage.")
    if len(pool) < need:
        ctx.note(f"{need} shots are needed but the footage gives {len(pool)} separate moments; some appear twice. Add clips, shorten --duration, or raise --every.")
    if a.order == "given":
        idx = {p: j for j, p in enumerate(a.input)}
        pool.sort(key=lambda h: (idx[h["file"]], h["start"]))
        seq = [pool[int(j * len(pool) / need)] if len(pool) >= need else pool[j % len(pool)] for j in range(need)]
    else:
        pool.sort(key=lambda h: -h["score"])
        use = pool[:need]
        while len(use) < need:
            use += pool[:need - len(use)]
        seq = [use[0]] + use[2:] + ([use[1]] if len(use) > 1 else [])
        for j in range(1, len(seq) - 1):          # avoid the same file twice in a row
            if seq[j]["file"] == seq[j - 1]["file"]:
                r = next((q for q in range(j + 1, len(seq)) if seq[q]["file"] != seq[j]["file"]), None)
                if r:
                    seq[j], seq[r] = seq[r], seq[j]
    tr = a.transition
    for j, (h, d) in enumerate(zip(seq, lens)):
        t = tr if tr != "auto" else ("cut" if j % 4 else ["whip", "flash", "zoom"][(j // 4) % 3])
        sp = 1.0 if h["room"] >= d else max(.25, h["room"] / d * .98)
        shots.append(dict(file=h["file"], start=round(h["start"], 3), length=round(float(d), 4), speed=round(sp, 3), transition=t if j else "cut", score=h["score"]))
    p = dict(music=a.music, music_start=round(a.music_start + offset, 4), bpm=B["bpm"] if B else None, shots=shots, card=round(card, 3))
    if hasattr(a, "title"):
        T = [dict(text=a.title.replace("\\n", "\n"), start=.25, end=min(2.6, body * .4), position="center", style="rise")] if a.title else []
        for c in a.caption:
            try:
                r, txt = c.split("=", 1)
                s, e = (float(x) for x in r.split("-"))
            except ValueError:
                raise VfxError("--caption is 'START-END=TEXT', e.g. '3-5=Main stage'")
            T.append(dict(text=txt.replace("\\n", "\n"), start=s, end=e, position="bottom", style="lower-third"))
        p["text"] = T
    return p


def assemble(a, ctx, P):
    fps, W, H = ctx.fps, ctx.W, ctx.H
    ends = np.cumsum([s["length"] for s in P["shots"]])
    edges = [0] + [int(round(e * fps)) for e in ends]
    body, card = edges[-1], int(round(P.get("card", 0) * fps)) if getattr(a, "logo", None) else 0
    n = body + card
    lk = getattr(a, "look", "none")
    srcs, tail = [], int(.35 * fps)
    for s in P["shots"]:
        m = probe(s["file"])
        f = min(m.fps, 120) if m.fps and s["speed"] < .75 else fps
        ex = ""
        if lk != "none":
            q = FrameSource(m, 270, 480, 4, start=0, fit=ctx.fit, focus=ctx.focus)
            b = grade.measure(q, 6)
            q.close()
            cube = ctx.cache / f"reel-{lk}-{grade.tag(s['file'], lk)}.cube"
            grade.write_cube(cube, lambda x: grade.look(x, lk, .85, b))
            ex = f"format=gbrp10le,lut3d=file='{grade.esc(cube)}':interp=tetrahedral"
        r = FrameSource(m, W, H, f, start=s["start"], fit=ctx.fit, focus=ctx.focus, vf_extra=ex, ctx=ctx)
        srcs.append((r, s, Retimer(r, "flow", H) if s["speed"] < .75 and not m.is_image else None))

    def shot(j, i):
        """Frame i of shot j; may run past its end during a transition."""
        r, s, rt = srcs[j]
        if r.m.is_image:
            z = 1 + .06 * i / max(1, edges[j + 1] - edges[j])
            return cv2.warpAffine(r.get(0), np.float32([[z, 0, W / 2 * (1 - z)], [0, z, H / 2 * (1 - z)]]), (W, H), flags=cv2.INTER_LINEAR)
        x = i / fps * r.fps * s["speed"]
        return rt(x) if rt else r.get(int(round(x)))
    mix = {}

    def picture(i):
        i = min(i, body - 1)
        j = int(np.searchsorted(edges, i, "right")) - 1
        k = i - edges[j]
        f = shot(j, k)
        tr = P["shots"][j]["transition"]
        L = {"cut": 0, "flash": .16, "whip": .26, "zoom": .3}.get(tr, .5)
        q = int(min(L * fps, (edges[j + 1] - edges[j]) * .6))
        if j and k < q:
            if tr == "flash":
                f = np.clip(f + 230. * (1 - k / q) ** 2, 0, 255).astype(np.uint8)
            else:
                mx = mix.setdefault(tr, Mixer(W, H, tr, seed=ctx.seed))
                f = mx(shot(j - 1, edges[j] - edges[j - 1] + k), f, (k + 1) / (q + 1))
        if a.punch > 0 and j and tr in ("cut", "flash"):
            z = 1 + a.punch * np.exp(-k / fps * 9)
            if z > 1.002:
                f = cv2.warpAffine(f, np.float32([[z, 0, W / 2 * (1 - z)], [0, z, H / 2 * (1 - z)]]), (W, H), flags=cv2.INTER_LINEAR)
        return f
    txt = None
    if P.get("text"):
        for t in P["text"]:
            if t["end"] > body / fps + .01:
                raise VfxError(f"Text '{t['text']}' ends at {t['end']}s but the shots end at {body / fps:.2f}s.")
        t1 = min(body, int(np.ceil(max(t["end"] for t in P["text"]) * fps)) + 1)
        txt = browser.render_remotion("Title", dict(items=P["text"], fontFile=browser.data_uri(a.font_file) if a.font_file else None, color="#ffffff", accent=a.accent), W, H, fps, t1)
    end = None
    if card:
        la = SimpleNamespace(logo=a.logo, style=a.logo_style, width=.62, accent=a.accent, tagline=a.tagline, tagline_color="#ffffff", font_file=a.font_file, depth=.14)
        hold = min(1.4, card / fps * .45)
        end = logofx.art(la, ctx, W, H, card / fps, hold)
        ec = color(a.end_color)

    def frame(i):
        if i >= body:
            u = ease((i - body + 1) / (.35 * fps))
            last = shot(len(srcs) - 1, i - edges[-2]) if u < 1 else 0
            return browser.over((last * (1 - u) + ec * u).astype(np.uint8) if u < 1 else np.full((H, W, 3), ec, np.uint8), end.get(i - body))
        f = picture(i)
        return browser.over(f, txt.get(i)) if txt and i < txt.n else f

    D = n / fps
    au = np.zeros((int(D * SR), 2), np.float32)
    if P.get("music"):
        audio.add(au, audio.fade(audio.load(P["music"], P["music_start"], D), .01, min(1.5, D / 5)), 0)
    if a.clip_db > -90 or not P.get("music"):
        g = 10 ** ((a.clip_db if a.clip_db > -90 else 0) / 20)
        for j, s in enumerate(P["shots"]):
            if srcs[j][0].m.has_audio and s["speed"] == 1:
                audio.add(au, audio.fade(audio.load(s["file"], s["start"], s["length"]), .015, .03), edges[j] / fps, g)
    if not getattr(a, "no_fx", True):
        for j, s in enumerate(P["shots"]):
            if s["transition"] not in ("cut", "flash"):
                x, lead = audio.sfx("whoosh", .55, ctx.seed + j)
                audio.add(au, x, edges[j] / fps + .1 - lead, .32)
        if card:
            audio.add(au, logofx.sting(card / fps, min(1.4, card / fps * .45), ctx.seed), body / fps, .7)
    if np.abs(au).max() < 1e-4:
        au = None
    return Clip(D, frame, au, focus=min(1.4, D / 2), loudness=getattr(a, "lufs", -14), sidecar=dict(plan=P))
