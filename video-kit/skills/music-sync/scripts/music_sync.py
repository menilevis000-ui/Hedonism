#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

import montage


def build_parser():
    ap = v.parser("חיתוך קליפים ותמונות לפי הקצב של שיר", inp="inputs", inp_help="הקליפים והתמונות, לפי הסדר", nargs="+")
    ap.add_argument("--music", required=True, help="קובץ השיר")
    ap.add_argument("--every", type=int, default=2, help="חיתוך בכל כמה פעימות (1 מהיר מאוד, 4 רגוע)")
    ap.add_argument("--duration", type=v.positive, default=30, help="אורך הסרטון בשניות")
    ap.add_argument("--music-start", type=v.secs, default=0.0, help="מאיזה רגע בשיר להתחיל")
    ap.add_argument("--order", choices=["given", "shuffle"], default="given", help="סדר הקליפים")
    ap.add_argument("--original-audio", type=v.unit, default=0.0, help="עוצמת השמע המקורי ברקע 0-1")
    ap.add_argument("--size", type=v.size, default="1080x1920", help="גודל הפלט")
    ap.add_argument("--fps", type=int, default=30, help="פריימים לשנייה")
    return ap


def main(a):
    if a.every < 1:
        v.die("--every חייב להיות 1 לפחות")
    infs = [v.video_info(p) for p in a.inputs]
    mu = v.probe(a.music)
    if a.dry_run and v.os.environ.get("VKIT_FAKE_PROBE"):
        bpm, ts, st = 120, [k * .5 for k in range(240)], [.5] * 240
    else:
        bpm, ts, st = v.beats(v.audio(a.music))
    dur = min(a.duration, mu.dur - a.music_start) if mu.dur else a.duration
    if dur < 1:
        v.die("--music-start קרוב מדי לסוף השיר")
    cuts = montage.beat_cuts(ts, st, dur, a.every, a.music_start)
    lens = [round(b - c, 3) for c, b in zip(cuts, cuts[1:])]
    print(f"קצב: {bpm:.1f} BPM, {len(lens)} חיתוכים", file=sys.stderr)
    montage.build(a, a.inputs, infs, montage.plan(infs, lens, a.order), a.music, a.music_start, *a.size, a.fps, original=a.original_audio)


if __name__ == "__main__":
    main(build_parser().parse_args())
