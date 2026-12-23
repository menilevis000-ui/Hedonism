#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def parts(s):
    out = []
    for p in s.split(","):
        r, sep, k = p.rpartition(":")
        try:
            k = float(k)
            assert sep and .1 <= k <= 20
            out.append((*v.ranges(r)[0], k))
        except (ValueError, AssertionError, IndexError):
            raise v.argparse.ArgumentTypeError("פורמט: 0-2:1,2-3.5:0.3,3.5-6:2 (מהירות בין 0.1 ל-20)")
    return out


def build_parser():
    ap = v.parser("שינוי מהירות: הילוך איטי, האצה, ספיד-ראמפ והקפאת פריים")
    ap.add_argument("--speed", type=v.positive, default=0.5, help="מהירות לכל הסרטון: 0.5 איטי פי 2, 2 מהיר פי 2")
    ap.add_argument("--ramp", type=parts, help="מהירות לפי קטעים, למשל 0-2:1,2-3.5:0.3,3.5-6:2")
    ap.add_argument("--freeze", type=v.secs, help="הקפאת התמונה בזמן הזה")
    ap.add_argument("--freeze-for", type=v.positive, default=1.0, help="משך ההקפאה בשניות")
    ap.add_argument("--smooth", action="store_true", help="יצירת פריימי ביניים להילוך איטי חלק (עיבוד איטי)")
    ap.add_argument("--mute", action="store_true", help="ללא שמע")
    return ap


def tempo(k):
    c = []
    while k < .5:
        c.append(.5); k /= .5
    while k > 2:
        c.append(2); k /= 2
    return ",".join(f"atempo={q:g}" for q in [*c, k])


def main(a):
    i = v.video_info(a.input)
    aud = i.audio and not a.mute
    if a.freeze is not None:
        t = min(a.freeze, max(0, i.dur - 1 / i.fps))
        seg = [(0, t, 1), (t, None, "freeze"), (t, i.dur, 1)]
        seg = [s for s in seg if s[2] == "freeze" or s[1] - s[0] > .02]
    elif a.ramp:
        seg, p = [], 0.0
        for s, e, k in sorted(a.ramp):
            if s < p - 1e-6:
                v.die("יש חפיפה בין הקטעים ב---ramp")
            if s >= i.dur:
                v.die(f"קטע שמתחיל ב-{s:g} נמצא אחרי סוף הסרטון ({i.dur:.1f} שניות)")
            if s > p + .02:
                seg.append((p, s, 1))
            p = min(e, i.dur)
            seg.append((s, p, k))
        if p < i.dur - .02:
            seg.append((p, i.dur, 1))
    else:
        if not .1 <= a.speed <= 20:
            v.die("--speed בין 0.1 ל-20")
        seg = [(0, i.dur, a.speed)]
    n = len(seg)
    g = v.head(0, i) + f",split={n}" + "".join(f"[s{k}]" for k in range(n))
    if aud:
        g += f";[0:a]aresample=48000,asplit={n}" + "".join(f"[t{k}]" for k in range(n))
    lab = ""
    for k, (s, e, sp) in enumerate(seg):
        if sp == "freeze":
            g += (f";[s{k}]trim=start={s:.3f},setpts=PTS-STARTPTS,trim=end_frame=1,tpad=stop_mode=clone:stop_duration={a.freeze_for},"
                  f"fps={i.fps:g},trim=0:{a.freeze_for}[v{k}]")
            if aud:
                g += f";[t{k}]atrim=0:0.01,volume=0,apad,atrim=0:{a.freeze_for},asetpts=PTS-STARTPTS[a{k}]"
        else:
            slow = f",minterpolate=fps={i.fps:g}:mi_mode=mci:mc_mode=aobmc:vsbmc=1" if a.smooth and sp < 1 else f",fps={i.fps:g}"
            g += f";[s{k}]trim={s:.3f}:{e:.3f},setpts=(PTS-STARTPTS)/{sp:g}{slow}[v{k}]"
            if aud:
                g += f";[t{k}]atrim={s:.3f}:{e:.3f},asetpts=PTS-STARTPTS,{tempo(sp)}[a{k}]"
        lab += f"[v{k}]" + (f"[a{k}]" if aud else "")
    g += f";{lab}concat=n={n}:v=1:a={int(aud)}[v]" + ("[a]" if aud else "")
    v.ff(a, [a.input], g, amap="[a]" if aud else None)


if __name__ == "__main__":
    main(build_parser().parse_args())
