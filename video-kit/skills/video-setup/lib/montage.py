"""תכנון ובניית קליפים שחתוכים לפי הקצב. משמש את music-sync ואת auto-montage."""
import vlib as v


def beat_cuts(ts, st, dur, every, offset=0.0, varied=False):
    """זמני חיתוך. varied: פעימות חזקות מקבלות קצב מהיר יותר"""
    ts = [(t - offset, s) for t, s in zip(ts, st) if offset - 0.02 <= t < offset + dur - 0.25]
    cuts, last = [0.0], 0
    for k, (t, s) in enumerate(ts):
        step = max(1, every // 2) if varied and s > 0.7 else every
        if t < 0.2:
            last = k
        elif k - last >= step:
            cuts.append(round(max(t, 0), 3))
            last = k
    return cuts + [round(dur, 3)]


def plan(infs, lens, order, scores=None, step=0.5, seed=1):
    """לכל קטע בוחרים קליפ ונקודת התחלה. scores: ציון עניין לכל חצי שנייה, או None לסדר רציף"""
    import random
    n, rng = len(infs), random.Random(seed)
    pos, used, out, seq = [0.0] * n, [[] for _ in range(n)], [], list(range(n))
    for k, d in enumerate(lens):
        if order == "shuffle" and k % n == 0:
            rng.shuffle(seq)
        i = seq[k % n]
        inf = infs[i]
        if inf.dur <= d:
            out.append((i, 0.0, d))
            continue
        lim = inf.dur - d
        if scores is None:
            s = pos[i] if pos[i] <= lim else 0.0
            pos[i] = s + d
        else:
            best, s = None, 0.0
            for j in range(int(lim / step) + 1):
                a = j * step
                w = scores[i][j:j + max(1, round(d / step))]
                over = sum(max(0, min(a + d, e) - max(a, b)) for b, e in used[i]) / d
                q = (float(sum(w)) / len(w) if len(w) else 0) - 3 * over
                if best is None or q > best:
                    best, s = q, a
            used[i].append((s, s + d))
        out.append((i, round(s, 3), d))
    return out


def build(args, clips, infs, plan_, music, offset, w, h, fps, vf="", tail="", original=0.0, fade=1.0, src=None):
    """כל קטע נפתח כקלט נפרד עם חיפוש מהיר, כך שגם קבצים ארוכים לא נקראים במלואם"""
    inputs, ci, cl = [], [], []
    for k, (i, s, d) in enumerate(plan_):
        if v.is_image(clips[i]):
            inputs.append(["-loop", "1", "-t", f"{d + .5:.3f}", clips[i]])
        else:
            inputs.append(["-ss", f"{s:.3f}", "-t", f"{d + .5:.3f}", clips[i]])
        ci.append(infs[i])
        cl.append((k, 0.0, d))
    total = sum(p[2] for p in plan_)
    g = v.concat_graph(cl, ci, w, h, fps, with_audio=original > 0, vf=vf)
    if tail:
        g = g.replace("[v]", "[vj]") + f";[vj]{tail}[v]"
    m = len(inputs)
    inputs.append(["-ss", f"{offset:.3f}", music])
    g += (f";[{m}:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{total:.3f},"
          f"afade=t=out:st={max(0, total - fade):.3f}:d={fade}[m]")
    if original > 0:
        g = g.replace("[a];", "[orig];") + f";[orig]volume={original}[o];[m][o]amix=inputs=2:normalize=0,alimiter=limit=0.95[aout]"
        am = "[aout]"
    else:
        am = "[m]"
    return v.ff(args, inputs, g, src=src or clips[0], amap=am, dur=total)
