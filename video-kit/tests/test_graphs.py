#!/usr/bin/env python3
"""בודק כל פקודה ב-dry-run, בכל האפשרויות, ומאמת מול libavfilter שכל גרף חוקי.
הגרף נבנה בזיכרון בלבד: שום פריים לא עובר ושום קובץ וידאו לא נוצר או נקרא."""
import argparse, ctypes as C, ctypes.util, glob, json, os, re, shlex, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_docs as bd

L = C.CDLL(ctypes.util.find_library("avfilter")); U = C.CDLL(ctypes.util.find_library("avutil"))
L.avfilter_graph_alloc.restype = C.c_void_p
L.avfilter_graph_parse_ptr.argtypes = [C.c_void_p, C.c_char_p, C.c_void_p, C.c_void_p, C.c_void_p]
L.avfilter_graph_config.argtypes = [C.c_void_p, C.c_void_p]
L.avfilter_graph_free.argtypes = [C.c_void_p]
LOG = os.open("/tmp/vkit-av.log", os.O_RDWR | os.O_CREAT | os.O_TRUNC)


U.av_expr_parse_and_eval.argtypes = [C.POINTER(C.c_double), C.c_char_p, C.POINTER(C.c_char_p), C.POINTER(C.c_double)] + [C.c_void_p] * 5 + [C.c_int, C.c_void_p]
NAMES = (C.c_char_p * 5)(b"W", b"H", b"in", b"on", None)


def camera_ok(g):
    """perspective מפענח ביטויים רק בזמן ריצה, לכן מחשבים אותם כאן לאורך 10 שניות"""
    for m in re.finditer(r"perspective=(.*?):interpolation", g):
        q = dict(re.findall(r"([xy]\d)='([^']*)'", m[1]))
        for on in range(0, 300, 3):
            p = {}
            for k, e in q.items():
                r = C.c_double()
                if U.av_expr_parse_and_eval(C.byref(r), e.encode(), NAMES, (C.c_double * 4)(1920, 1080, on, on), None, None, None, None, None, 0, None) < 0:
                    return f"ביטוי לא חוקי {k}: {e[:200]}"
                p[k] = r.value
            if len(p) != 8 or not (-1 <= p["x0"] < p["x1"] <= 1921 and -1 <= p["y0"] < p["y2"] <= 1081):
                return f"המצלמה חורגת מהתמונה בפריים {on}: {p}"


def valid(cmd):
    g = cmd[cmd.index("-filter_complex") + 1]
    if e := camera_ok(g):
        return e
    n, pre = [0], []

    def src(m):
        n[0] += 1
        k = f"zz{n[0]}"
        pre.append((f"color=s=1920x1080:r=30:d=10,format=yuv420p" if m[2] == "v" else "anullsrc=r=48000:cl=stereo") + f"[{k}]")
        return f"[{k}]"
    g = re.sub(r"\[(\d+):([va])\]", src, g)
    outs = [cmd[i + 1] for i, c in enumerate(cmd) if c == "-map" and cmd[i + 1].startswith("[")]
    for o in outs:
        g += f";{o}{'anullsink' if o.startswith('[a') or o.startswith('[m') or o.startswith('[y') else 'nullsink'}"
    g = ";".join([*pre, g])
    old = os.dup(2); os.dup2(LOG, 2); os.ftruncate(LOG, 0); os.lseek(LOG, 0, 0)
    p = C.c_void_p(L.avfilter_graph_alloc())
    r = L.avfilter_graph_parse_ptr(p, g.encode(), None, None, None)
    r = r if r < 0 else L.avfilter_graph_config(p, None)
    L.avfilter_graph_free(C.byref(p))
    os.dup2(old, 2); os.close(old)
    return None if r >= 0 else os.pread(LOG, 3000, 0).decode(errors="replace")[-700:] + "\nGRAPH: " + g[:900]


EXTRA = {
 "fx-cinematic": ["c.mp4 --fps24 --bars 0", "c.mp4 --bloom 0 --grain 0 --vignette 0", "c.mp4 --preview"],
 "fx-shake": ["c.mp4 --at 1,2,3.5"], "fx-zoom": ["c.mp4 --mode punch --at 1,3 --focus 0.2,0.8", "c.mp4 --mode pulse --at 1,2,3"],
 "fx-speed": ["c.mp4 --speed 0.2", "c.mp4 --speed 8 --mute", "c.mp4 --freeze 2", "c.mp4 --freeze 0", "c.mp4 --ramp 0-2:1,2-3.5:0.3,3.5-6:2"],
 "fx-greenscreen": ["c.mp4 --bg 112233", "c.mp4 --bg b.mp4 --key 0047BB"],
 "logo-reveal": [f"l.png --style {s}" for s in ("fade", "pop", "slide", "wipe", "shine")],
 "logo-watermark": ["c.mp4 --logo l.png --ranges 1-3,5-6"],
 "transitions": [f"a.mp4 b.mp4 --type {t}" for t in bd.load("transitions").TYPES] + ["a.mp4 b.mp4 c.mp4 d.mp4 --type whip,glitch,cut --size 1080x1920 --fit pad"],
 "captions-style": ["c.mp4 --subs {srt} --max-words 2 --offset -0.5", "c.mp4 --subs {json} --style highlight"],
 "text-title": ['c.mp4 --text "Hello {{x}}" --subtitle "Sub, \'q\'" --style lower'],
 "color-grade": ["c.mp4 --ranges 1-2"], "color-correct": ["c.mp4 --exposure 0.5 --temperature -0.6 --contrast 1.1 --saturation 1.2 --sharpen 0.4", "c.mp4 --auto 0"],
 "music-sync": ["a.mp4 b.jpg --music s.mp3 --original-audio 0.3 --duration 8", "a.mp4 --music s.mp3 --every 4 --order shuffle"],
 "music-mix": ["c.mp4 --music s.mp3 --no-duck", "c.mp4 --music s.mp3 --voice 0"], "audio-clean": ["c.mp4 --noise 0"],
 "auto-montage": ["a.mp4 b.jpg --music s.mp3 --look none", "a.mp4 --music s.mp3 --original-audio 0.2 --title שלום --pace fast"],
 "video-cut": ["c.mp4 --remove 1-2,4-5 --rotate 90 --mirror", "c.mp4 --crop 0.1,0.1,0.5,0.5"],
 "video-export": ["c.mp4 --max-mb 15", "c.mp4 --no-loudness --fit pad", "c.mp4 --fit cover"],
}
BAD = [("fx-light", "c.mp4 --style strobe --rate 8"), ("fx-zoom", "c.mp4 --amount 9"), ("transitions", "a.mp4"), ("transitions", "a.mp4 b.mp4 --type nope"),
       ("track-object", "c.mp4"), ("track-object", "c.mp4 --detect dragon"), ("video-cut", "c.mp4 --keep 5-2"), ("fx-glow", "c.mp4 --color red"),
       ("fx-vhs", "c.mp4 --stamp שלום"), ("captions-auto", "c.mp4 --translate"), ("3d-text", "--text x -o a.mp4"), ("fx-greenscreen", "c.mp4 --bg missing.mp4 ".strip())]


def cases(tmp):
    srt, js = tmp / "s.srt", tmp / "s.json"
    srt.write_text("1\n00:00:01,000 --> 00:00:03,500\nשלום לכולם, זה Test 100%\n\n2\n00:00:04,000 --> 00:00:06,000\nשורה\nשנייה\n", "utf-8")
    js.write_text(json.dumps({"segments": [{"start": 1, "end": 2, "text": "א ב", "words": [{"start": 1, "end": 1.4, "word": "א"}, {"start": 1.5, "end": 2, "word": "ב"}]}]}))
    for _, items in bd.CAT:
        for name, (_, _, cli, _) in items.items():
            if name in ("video-help", "video-setup"):
                continue
            base = cli.replace("*.mp4", "a.mp4 b.mp4").replace("talk.srt", "{srt}")
            yield name, base
            for a in bd.load(name).build_parser()._actions:
                if a.choices and a.option_strings:
                    for c in a.choices:
                        x = f" {a.option_strings[-1]} {c}"
                        if name == "fx-background" and c in ("color", "image"):
                            x += " --bg 112233"
                        if name == "captions-auto" and "--model" in x:
                            pass
                        yield name, base + x
            for e in EXTRA.get(name, []):
                yield name, e.replace("{{", "{").replace("}}", "}")
    for n, b in BAD:
        yield n, "!" + b


def run(t, tmp):
    name, cli = t
    bad = cli.startswith("!")
    s = ROOT / "skills" / name / "scripts" / f"{name.replace('-', '_')}.py"
    args = shlex.split(cli.lstrip("!").replace("{srt}", str(tmp / "s.srt")).replace("{json}", str(tmp / "s.json")))
    env = dict(os.environ, VKIT_KEEP_TMP="1", VKIT_NOEXEC="1", TMPDIR=str(tmp), PYTHONDONTWRITEBYTECODE="1")
    if not (bad and "missing" in cli):
        env["VKIT_FAKE_PROBE"] = "1920,1080,30,10,1"
    r = subprocess.run([sys.executable, str(s), *args, "--dry-run"], capture_output=True, text=True, env=env, cwd=tmp)
    return t, bad, r


def main():
    import shutil, tempfile
    tmp = Path(tempfile.mkdtemp())
    n = graphs = 0; fails = []
    with ThreadPoolExecutor(os.cpu_count()) as ex:
        for t, bad, r in ex.map(lambda c: run(c, tmp), list(cases(tmp))):
            n += 1
            if bad:
                if r.returncode == 0 or "Traceback" in r.stderr:
                    fails.append((t, "קלט שגוי לא נדחה כראוי: " + r.stderr[-300:]))
                continue
            if r.returncode or not r.stdout.strip():
                fails.append((t, r.stderr[-600:])); continue
            for line in r.stdout.splitlines():
                if line.startswith('{"ffmpeg"'):
                    c = json.loads(line)["ffmpeg"]; graphs += 1
                    e = valid(c)
                    if e:
                        fails.append((t, e))
    left = [p for p in tmp.rglob("*") if p.suffix in (".mp4", ".mov", ".gif", ".webm", ".srt") and p.name != "s.srt"]
    shutil.rmtree(tmp)
    for t, e in fails:
        print("✗", *t, "\n   ", e, "\n")
    print(f"{n} הרצות יבשות, {graphs} גרפים אומתו, {len(fails)} כשלים, {len(left)} קובצי פלט נוצרו")
    return bool(fails or left)


if __name__ == "__main__":
    sys.exit(main())
