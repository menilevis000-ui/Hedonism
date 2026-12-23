#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

import importlib.util
import montage


def looks():
    p = Path(__file__).resolve().parents[2] / "color-grade" / "scripts" / "color_grade.py"
    s = importlib.util.spec_from_file_location("color_grade", p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m.LOOKS


def build_parser():
    ap = v.parser("עריכה אוטומטית מלאה: בוחר את הרגעים הטובים, חותך לקצב, מעצב צבע ומוסיף כותרת", inp="inputs", inp_help="כל הקליפים והתמונות", nargs="+")
    ap.add_argument("--music", required=True, help="קובץ השיר")
    ap.add_argument("--duration", type=v.positive, default=30, help="אורך הסרטון בשניות")
    ap.add_argument("--pace", choices=["slow", "medium", "fast"], default="medium", help="קצב העריכה")
    ap.add_argument("--look", choices=["none", *looks()], default="teal-orange", help="מראה הצבע")
    ap.add_argument("--title", default="", help="כותרת פתיחה")
    ap.add_argument("--music-start", type=v.secs, default=0.0, help="מאיזה רגע בשיר להתחיל")
    ap.add_argument("--original-audio", type=v.unit, default=0.0, help="עוצמת השמע המקורי ברקע 0-1")
    ap.add_argument("--size", type=v.size, default="1080x1920", help="גודל הפלט")
    ap.add_argument("--fps", type=int, default=30, help="פריימים לשנייה")
    return ap


def main(a):
    infs = [v.video_info(p) for p in a.inputs]
    mu = v.probe(a.music)
    fake = a.dry_run and v.os.environ.get("VKIT_FAKE_PROBE")
    v.outpath(a, a.inputs[0])
    if fake:
        bpm, ts, st, sc = 120, [k * .5 for k in range(240)], [.5] * 240, None
    else:
        import numpy as np
        bpm, ts, st = v.beats(v.audio(a.music))
        print(f"קצב: {bpm:.1f} BPM. מנתח {len(infs)} קבצים", file=sys.stderr)
        sc = [np.ones(1) if v.is_image(p) else v.interest(p, i) for p, i in zip(a.inputs, infs)]
    dur = min(a.duration, mu.dur - a.music_start) if mu.dur else a.duration
    if dur < 1:
        v.die("--music-start קרוב מדי לסוף השיר")
    cuts = montage.beat_cuts(ts, st, dur, {"slow": 8, "medium": 4, "fast": 2}[a.pace], a.music_start, varied=True)
    lens = [round(q - p, 3) for p, q in zip(cuts, cuts[1:])]
    W, H = a.size
    tail = [] if a.look == "none" else [f"format=gbrp,{looks()[a.look]}"]
    tail.append("format=yuv420p")
    if a.title:
        px = round(min(W, H) * .11)
        p = v.tmpfile(".ass")
        fx = "{\\pos(%d,%d)\\fscx40\\fscy40\\t(0,180,\\fscx110\\fscy110)\\t(180,280,\\fscx100\\fscy100)\\fad(0,250)}" % (W // 2, H // 2)
        p.write_text(v.ass_file(W, H, [v.ass_style("T", "Heebo Black", px, "FFFFFF", bw=px * .05, sh=px * .04, align=5, bold=False)],
                                [v.ass_event(.2, min(3, dur), "T", fx + v.ass_text(a.title))]), "utf-8")
        tail.append(v.ass_filter(p))
    tail += [f"fade=t=in:d=0.3,fade=t=out:st={max(0, dur - .6):.3f}:d=0.6"]
    montage.build(a, a.inputs, infs, montage.plan(infs, lens, "given", sc), a.music, a.music_start, W, H, a.fps, tail=",".join(tail), original=a.original_audio)


if __name__ == "__main__":
    main(build_parser().parse_args())
