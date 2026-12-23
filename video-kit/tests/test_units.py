#!/usr/bin/env python3
"""בדיקות יחידה על מערכים אקראיים ושמע סינתטי. לא נקרא ולא נוצר וידאו."""
import itertools, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import build_docs as bd
import numpy as np, vlib as v, tracking, montage
R = np.random.default_rng(0)
F = R.integers(0, 255, (180, 320, 3), np.uint8)
ok = bad = 0


def t(name, fn):
    global ok, bad
    try:
        r = fn(); assert r is not False, r
        ok += 1
    except Exception as e:
        bad += 1; print("✗", name, type(e).__name__, e)


def frame(f):
    return lambda: (lambda o: o.shape == F.shape and o.dtype == np.uint8)(f())


m = {n: bd.load(n) for _, i in bd.CAT for n in i if n != "video-help"}
orig = F.copy()
for k in (.1, 1):
    for i in range(8):
        t("glitch", frame(lambda: m["fx-glitch"].effect(F, i, k, 1, True)))
t("vhs", frame(lambda: m["fx-vhs"].effect(F, 3, 1.0, 1.0, 1, "PLAY", True)))
for k in m["fx-particles"].KINDS:
    t("particles " + k, frame(lambda: m["fx-particles"].Field(k, 320, 180).draw(F, 1.3)))
for s in ("neon", "dream"):
    t("glow " + s, frame(lambda: m["fx-glow"].effect(F, s, [255, 0, 90], .8, .3)))
for s in ("leak", "flare", "strobe"):
    t("light " + s, lambda: (lambda o: o.shape == (90, 160, 3) and np.isfinite(o).all())(m["fx-light"].light(s, .1, 160, 90, [1, .5, .2])))
for s in ("zoom", "flash", "rgb", "all"):
    t("pulse " + s, frame(lambda: m["music-pulse"].effect(F, .9, s)))
for s in ("none", "blur", "pixelate", "spotlight", "outline"):
    for b in ([50, 40, 80, 60], [-30, -30, 60, 60], [300, 170, 80, 80], [500, 500, 9, 9]):
        t(f"paint {s}", frame(lambda: m["track-object"].paint(F, b, s, (1, 2, 3))))
for b in ((10, 10), (0, 0), (319, 179), (900, 900)):
    t("paste", frame(lambda: m["track-object"].paste(F, R.integers(0, 255, (40, 50, 4), np.uint8), *b)))
for s in ("blur", "pixelate", "black"):
    t("hide", frame(lambda: m["track-faces"].hide(F.copy(), [300, 100, 60, 60], s, .25)))
t("המקור לא השתנה", lambda: np.array_equal(F, orig))
t("hide מוחק מידע", lambda: len(np.unique(m["track-faces"].hide(F.copy(), [50, 50, 60, 60], "pixelate", 0)[70:90, 70:90].reshape(-1, 3), axis=0)) < 30)

# מעקב
det = [[[10 + n, 10, 20, 20]] if n not in (5, 6, 7) else [] for n in range(20)]
t("link משלים חורים", lambda: all(len(z) == 1 for z in m["track-faces"].link(det, 5)))
t("link מאריך", lambda: [bool(z) for z in m["track-faces"].link([[]] * 6 + [[[1, 1, 9, 9]]] + [[]] * 6, 3)] == [False] * 3 + [True] * 7 + [False] * 3)
t("fill_gaps", lambda: np.allclose(v.fill_gaps([None, [0, 0, 1, 1], None, [2, 2, 1, 1], None])[:, 0], [0, 0, 1, 2, 2]))
t("smooth", lambda: len(v.smooth(np.arange(50.), 3)) == 50 and len(v.smooth(np.arange(4.), 9)) == 4)
x, y, w, h = m["track-reframe"].window(1900, 500, 1920, 1080, 1080, 1920)
t("reframe בגבולות", lambda: abs(x + w - 1920) < 1 and y == 0 and abs(w / h - 9 / 16) < 1e-6)
t("detector", lambda: isinstance(v.Detector("person", .001)(F), list))
t("faces", lambda: isinstance(v.FaceFinder(320, 180)(F), list))
mt = m["fx-background"].Matte(320, 180)
t("matte", lambda: all((lambda o: o.shape == (180, 320) and o.min() >= 0 and o.max() <= 1.001)(mt(F)) for _ in range(2)))

# ייצוב חלק: תמונת רעש אחת שזזה במסלול ידוע, בזיכרון בלבד
import cv2, rail
tex = cv2.GaussianBlur(R.integers(0, 255, (420, 560), np.uint8), (0, 0), 2.5)
tex = cv2.normalize(tex, None, 0, 255, cv2.NORM_MINMAX)


def moving(path):
    return lambda: (cv2.warpAffine(tex, np.float32([[1, 0, -120 + x], [0, 1, -90 + y]]), (320, 240), flags=cv2.INTER_CUBIC) for x, y in path)


T = np.arange(120) / 30
walk = np.stack([T * 8 + 3 * np.sin(T * 5), 2 * np.cos(T * 6)], 1)
P, lost = rail.measure(moving(walk)())
t("מדידת תנועה", lambda: not lost and np.abs(P[:, :2] - (walk - walk[0])).max() < .4)
mt, z, lv, b0, b1 = rail.solve(moving(walk), 320, 240, 30, .2)
t(f"ייצוב חלק {b0[:2].round(2)} -> {b1[:2].round(2)}", lambda: b1[0] < b0[0] / 4 and b1[1] < b0[1] / 4 and z <= 1.2 and lv == "line")
turn = np.stack([60 * np.tanh((T - 2) * 2), 2 * np.sin(T * 9)], 1)
r2 = rail.solve(moving(turn), 320, 240, 30, .08)
t(f"פנייה חדה: רמה {r2[2]}", lambda: r2[2] != "line" and r2[1] <= 1.08 and r2[4][1] < r2[3][1])


def dies(fn):
    try:
        fn()
    except SystemExit:
        return True
    return False


t("מעבר צילום נדחה", lambda: dies(lambda: rail.solve(lambda: itertools.chain(moving(walk[:40])(), (255 - np.rot90(g, 2) for g in moving(walk[40:])())), 320, 240, 30)))

# קצב: הקשות ב-125 BPM עם רעש
sr = 22050; x = R.normal(0, .01, sr * 20)
for k in range(int(20 / .48)):
    p = int((k * .48 + .1) * sr); q = np.arange(2000); x[p:p + 2000] += (np.sin(q * .02) * np.exp(-q / 400))[:len(x) - p]
bpm, ts, st = v.beats(x.astype(np.float32))
t(f"bpm {bpm:.1f}", lambda: abs(bpm - 125) < 1.5)
err = np.abs((ts[2:-2] - .1 + .24) % .48 - .24)
t(f"דיוק פעימות {err.max():.3f}", lambda: err.max() < .035)
c = montage.beat_cuts(ts, st, 12, 2)
t("beat_cuts", lambda: c[0] == 0 and c[-1] == 12 and all(b - a > .2 for a, b in zip(c, c[1:])))
I = [v.Info(100, 100, 30, 10, True), v.Info(100, 100, 30, .5, True)]
sc = [np.r_[np.zeros(10), np.ones(4), np.zeros(6)], np.ones(1)]
t("plan בוחר את הרגע הטוב", lambda: montage.plan(I[:1], [2.0], "given", sc)[0] == (0, 5.0, 2.0))
t("plan לא חוזר על עצמו", lambda: len({p[1] for p in montage.plan(I[:1], [1.] * 5, "given", sc)}) == 5)

with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "a.wav"; q = np.arange(48000 * 6) / 48000
    v.write_wav(p, np.sin(q * 2000) * .5 * ((q < 2) | (q > 4)))
    s = v.silences(p)
    t(f"silences {s}", lambda: len(s) == 1 and abs(s[0][0] - 2) < .05 and abs(s[0][1] - 4) < .05)
    t("keep", lambda: np.allclose(m["auto-edit"].keep(s, 6, .1), [(0, 2.1), (3.9, 6)], atol=.05))
    p2 = Path(d) / "x.srt"
    v.write_srt([{"start": 1.0, "end": 3661.5, "text": "שלום"}], p2)
    r = v.read_subs(p2)[0]
    t("srt הלוך ושוב", lambda: (r["start"], r["end"], r["text"]) == (1.0, 3661.5, "שלום"))
t("keep: שתיקה עד הסוף", lambda: m["auto-edit"].keep([(3, None)], 6, .1) == [(0, 3.1)])
for k in m["sound-fx"].KINDS:
    t("synth " + k, lambda: (lambda a: np.isfinite(a).all() and abs(np.abs(a).max() - 1) < 1e-6)(m["sound-fx"].synth(k)[0]))
t("track", lambda: np.abs(m["sound-fx"].track([("riser", 1), ("impact", 4.9)], 5, .6)).max() <= 1)

d = np.full(100, .02); d[[30, 60]] = .8; d[70:90] = .5
t("scenes", lambda: m["auto-scenes"].cuts(d, 30, .5, .5) == [0, 1, 2])
g = m["auto-highlights"].choose(R.random(60), 30, 9, 3)
t("highlights", lambda: len(g) == 3 and all(b[0] >= a[1] - 1e-6 for a, b in zip(g, g[1:])))
lo, hi, gn, gm = m["color-correct"].analyse(np.clip(R.normal([90, 110, 150], 25, (20000, 3)), 0, 255), 1)
t("איזון לבן", lambda: gn[0] < 1 < gn[2] and lo < hi)
cu = m["color-match"].cube((np.array([50., 0, 0]), np.array([20., 10, 10])),) if False else m["color-match"].cube((np.array([50., 0, 0]), np.array([20., 9, 9])), (np.array([50., 0, 0]), np.array([20., 9, 9])), 1, 5).split("\n")
t("LUT זהות", lambda: len(cu) == 1 + 125 + 1 and np.allclose([float(z) for z in cu[2].split()], [.25, 0, 0], atol=.01))
t("ass_time", lambda: v.ass_time(59.999) == "0:01:00.00" and v.ass_color("FF8000") == "&H000080FF")
print(f"{ok} עברו, {bad} נכשלו"); sys.exit(bool(bad))
