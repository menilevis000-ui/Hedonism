#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

TYPES = {"fade": "fade", "black": "fadeblack", "flash": "fadewhite", "dissolve": "dissolve", "slide-left": "slideleft", "slide-right": "slideright",
         "slide-up": "slideup", "slide-down": "slidedown", "smooth-left": "smoothleft", "smooth-right": "smoothright", "wipe": "wiperight",
         "circle": "circleopen", "circle-close": "circleclose", "radial": "radial", "zoom": "zoomin", "pixelize": "pixelize", "blur": "hblur",
         "squeeze": "squeezeh", "slices": "hrslice", "diagonal": "diagtl", "cover": "coverleft", "reveal": "revealleft", "whip": "", "glitch": "", "cut": ""}


def custom(kind):
    pl = lambda c, x: f"if(eq(PLANE,0),{c}0({x},Y),if(eq(PLANE,1),{c}1({x},Y),{c}2({x},Y)))"
    if kind == "whip":  # החלקה מהירה עם מריחת תנועה
        # בלי st/ld: ב-xfade הם משותפים בין תהליכונים
        e = "((1-P)*(1-P)*(1+2*P))"
        at = [f"(X+W*({e}+{k:g}*(1-P)*P*(1-{e})))" for k in (0, .12, .24, .36, .48)]
        o = "+".join(f"if(lt({x},W),{pl('a', x)},{pl('b', x + '-W')})" for x in at)
        return f"({o})/5"
    h = "mod(abs(sin(floor(X/W*{0})*12.9898+floor(Y/H*{1})*78.233)*43758.5453),1)"
    return f"if(lt(0.7*{h.format(6, 30)}+0.3*{h.format(24, 60)},P),A,B)"


def build_parser():
    ap = v.parser("חיבור קליפים עם מעברים", inp="inputs", inp_help="שני קליפים או יותר, לפי הסדר", nargs="+")
    ap.add_argument("--type", default="fade", help="סוג המעבר, או כמה סוגים מופרדים בפסיק שיתחלפו: " + ", ".join(TYPES))
    ap.add_argument("--duration", type=v.positive, default=0.5, help="משך המעבר בשניות")
    ap.add_argument("--size", type=v.size, help="גודל הפלט, למשל 1080x1920. ללא ערך: כמו הקליפ הראשון")
    ap.add_argument("--fit", choices=["cover", "pad"], default="cover", help="התאמת קליפים בגודל אחר: חיתוך (cover) או שוליים שחורים (pad)")
    return ap


def main(a):
    if len(a.inputs) < 2:
        v.die("נדרשים שני קליפים לפחות")
    ty = [t.strip() for t in a.type.split(",")]
    for t in ty:
        if t not in TYPES:
            v.die(f"מעבר לא מוכר: {t}. האפשרויות: {', '.join(TYPES)}")
    inf = [v.video_info(p) for p in a.inputs]
    w, h = a.size or (inf[0].w, inf[0].h)
    fps, d = inf[0].fps, a.duration
    if ty != ["cut"] and min(i.dur for i in inf) <= 2 * d:
        v.die(f"כל קליפ חייב להיות ארוך מ-{2 * d:g} שניות. ניתן לקצר עם --duration")
    if ty == ["cut"]:
        g = v.concat_graph([(k, 0, i.dur) for k, i in enumerate(inf)], inf, w, h, fps, mode=a.fit)
        return v.ff(a, a.inputs, g, amap="[a]")
    g = []
    for k, i in enumerate(inf):
        g.append(v.head(k, i, fps) + f",{v.fit(w, h, a.fit)},trim=0:{i.dur:.3f},setpts=PTS-STARTPTS,settb=AVTB[c{k}]")
        g.append((f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo,apad" if i.audio else "anullsrc=r=48000:cl=stereo") + f",atrim=0:{i.dur:.3f}[s{k}]")
    pv, pa, t = "c0", "s0", inf[0].dur
    for k in range(1, len(inf)):
        n, q = ty[(k - 1) % len(ty)], d
        if n == "cut":
            q = 1 / fps
        x = f"custom:expr='{custom(n)}'" if n in ("whip", "glitch") else TYPES[n] or "fade"
        t -= q
        g.append(f"[{pv}][c{k}]xfade=transition={x}:duration={q:.4f}:offset={t:.3f}[x{k}]")
        g.append(f"[{pa}][s{k}]acrossfade=d={q:.4f}:c1=tri:c2=tri[y{k}]")
        pv, pa, t = f"x{k}", f"y{k}", t + inf[k].dur
    g.append(f"[{pv}]format=yuv420p[v]")
    v.ff(a, a.inputs, ";".join(g), amap=f"[{pa}]")


if __name__ == "__main__":
    main(build_parser().parse_args())
