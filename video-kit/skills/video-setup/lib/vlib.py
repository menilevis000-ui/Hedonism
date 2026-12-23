"""ספריית הבסיס של video-kit. כל הסקריפטים משתמשים בה."""
import argparse, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

CACHE = Path(os.environ.get("VIDEO_KIT_HOME", Path.home() / ".cache" / "video-kit"))
LIB = Path(__file__).resolve().parent
FONTS = LIB / "fonts"
VENV_PY = CACHE / "venv" / "bin" / "python"

# אם /video-setup התקין סביבת פייתון ייעודית, עוברים אליה אוטומטית
if VENV_PY.exists() and Path(sys.prefix) != CACHE / "venv" and not os.environ.get("VKIT_NOEXEC") \
        and getattr(sys.modules.get("__main__"), "__file__", None):
    os.environ["VKIT_NOEXEC"] = "1"
    os.execv(str(VENV_PY), [str(VENV_PY), *sys.argv])


def die(msg):
    sys.exit(f"שגיאה: {msg}")


def need(*mods):
    """ייבוא ספריות פייתון, עם הפניה ל-/video-setup אם חסר משהו."""
    import importlib
    out = []
    for m in mods:
        try:
            out.append(importlib.import_module(m))
        except ImportError:
            die(f"חסרה הספרייה {m}. יש להריץ את /video-setup")
    return out[0] if len(out) == 1 else out


_REL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
MODELS = {
    "silero_vad.onnx": (_REL + "silero_vad.onnx", "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"),
    "yolox_s.onnx": ("https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_s.onnx",
                     "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063"),
    "face_detection_yunet_2023mar.onnx": (
        "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"),
    "rvm_mobilenetv3_fp32.onnx": ("https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx",
                                  "88d4531297118f595bf2fd60f6f566aec2e559393802d1f436c380f0cbbd2828"),
}


def download(url, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f"{dst.name}.{os.getpid()}.part")
    r = subprocess.run(["curl", "-fsSL", "--retry", "3", "-o", str(tmp), url])
    if r.returncode:
        tmp.unlink(missing_ok=True)
        die(f"ההורדה נכשלה: {url}")
    return tmp


def model(name):
    """מודל קטן: יורד פעם אחת ונבדק מול חתימה"""
    import hashlib
    p = CACHE / "models" / name
    if not p.exists():
        url, sha = MODELS[name]
        print(f"מוריד את המודל {name}...", file=sys.stderr)
        tmp = download(url, p)
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != sha:
            tmp.unlink()
            die(f"הקובץ שהורד עבור {name} אינו תואם לחתימה הצפויה")
        tmp.replace(p)
    return p


def whisper(name):
    """מודל תמלול: יורד בשימוש הראשון"""
    import tarfile
    d = CACHE / "models" / f"sherpa-onnx-whisper-{name}"
    if not d.is_dir():
        print(f"מוריד מודל תמלול {name} (פעם אחת)...", file=sys.stderr)
        tmp = download(_REL + d.name + ".tar.bz2", d.with_name(d.name + ".tar.bz2"))
        x = Path(tempfile.mkdtemp(dir=d.parent))
        try:
            try:  # חילוץ מקבילי, מהיר פי כמה
                import indexed_bzip2
                f = indexed_bzip2.open(str(tmp), parallelization=os.cpu_count() or 1)
            except ImportError:
                import bz2
                f = bz2.open(tmp)
            with f, tarfile.open(fileobj=f, mode="r|") as t:
                for m in t:
                    if ".int8." in m.name or m.name.endswith("tokens.txt"):
                        t.extract(m, x, filter="data")
            (x / d.name).replace(d)
        finally:
            shutil.rmtree(x, ignore_errors=True)
            tmp.unlink(missing_ok=True)
    return d


# ---------- פרמטרים ----------
def parser(desc, inp="input", inp_help="קובץ הווידאו", nargs=None, out=True, video=True):
    ap = argparse.ArgumentParser(description=desc, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    if inp:
        ap.add_argument(inp, nargs=nargs, help=inp_help)
    if out:
        ap.add_argument("-o", "--output", help="קובץ הפלט (ברירת מחדל: שם המקור + שם הפקודה)")
        ap.add_argument("--overwrite", action="store_true", help="דריסת קובץ פלט קיים")
        ap.add_argument("--dry-run", action="store_true", help="הצגת הפעולה בלי לעבד וידאו")
    if out and video:
        ap.add_argument("--preview", action="store_true", help="תצוגה מקדימה מהירה: 5 שניות ראשונות ברזולוציה נמוכה")
        ap.add_argument("--crf", type=int, default=18, help="איכות: 14 מעולה, 18 גבוהה, 23 קובץ קטן")
    return ap


def color(s):
    """RRGGBB או #RRGGBB"""
    s = s.lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", s):
        raise argparse.ArgumentTypeError("צבע חייב להיות בפורמט RRGGBB, למשל FF2D75")
    return s.upper()


def unit(s):
    v = float(s)
    if not 0 <= v <= 1:
        raise argparse.ArgumentTypeError("ערך בין 0 ל-1")
    return v


def positive(s):
    v = float(s)
    if v <= 0:
        raise argparse.ArgumentTypeError("ערך גדול מ-0")
    return v


def secs(s):
    """12.5 או 1:23.4 או 0:01:23"""
    try:
        v = 0.0
        for p in str(s).split(":"):
            v = v * 60 + float(p)
        return v
    except ValueError:
        raise argparse.ArgumentTypeError(f"זמן לא תקין: {s}")


def times(s):
    return [secs(x) for x in s.split(",") if x.strip()]


def ranges(s):
    """2-4,7.5-9"""
    out = []
    for part in s.split(","):
        if not part.strip():
            continue
        a, _, b = part.partition("-")
        if not b or secs(b) <= secs(a):
            raise argparse.ArgumentTypeError(f"טווח לא תקין: {part} (דוגמה: 2-4,7.5-9)")
        out.append((secs(a), secs(b)))
    return out


def size(s):
    m = re.fullmatch(r"(\d+)x(\d+)", s)
    if not m or int(m[1]) < 2 or int(m[2]) < 2:
        raise argparse.ArgumentTypeError("גודל בפורמט 1080x1920")
    return int(m[1]) // 2 * 2, int(m[2]) // 2 * 2


def enable(rs):
    """תנאי זמן לפילטרים של ffmpeg"""
    return f":enable='{'+'.join(f'between(t,{a:g},{b:g})' for a, b in rs)}'" if rs else ""


def in_ranges(t, rs):
    return not rs or any(a <= t <= b for a, b in rs)


# ---------- מידע על קבצים ----------
class Info:
    def __init__(s, w, h, fps, dur, audio, trc="", video=True):
        s.w, s.h, s.fps, s.dur, s.audio, s.trc, s.video = w, h, fps, dur, audio, trc, video


def probe(path):
    if os.environ.get("VKIT_FAKE_PROBE"):  # לבדיקות בלבד: ללא קובץ אמיתי
        w, h, f, d, a = os.environ["VKIT_FAKE_PROBE"].split(",")
        return Info(int(w), int(h), float(f), float(d), a == "1")
    if not Path(path).is_file():
        die(f"הקובץ לא נמצא: {path}")
    r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                       capture_output=True, text=True)
    if r.returncode:
        die(f"לא ניתן לקרוא את {path}: {r.stderr.strip()}")
    j = json.loads(r.stdout)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    a = any(s["codec_type"] == "audio" for s in j["streams"])
    dur = float(j["format"].get("duration") or 0)
    if not v:
        return Info(0, 0, 0, dur, a, video=False)
    w, h = v["width"], v["height"]
    rot = next((int(d["rotation"]) for d in v.get("side_data_list", []) if "rotation" in d), 0)
    if abs(rot) % 180 == 90:
        w, h = h, w
    n, _, d = (v.get("avg_frame_rate") or "0/0").partition("/")
    fps = float(n) / float(d or 1) if float(d or 1) and float(n) else 30.0
    fps = min(fps, 60.0)
    if v.get("duration"):
        dur = float(v["duration"])
    return Info(w // 2 * 2, h // 2 * 2, round(fps, 3), dur, a, v.get("color_transfer", ""))


def video_info(path):
    i = probe(path)
    if not i.video:
        die(f"אין וידאו בקובץ {path}")
    return i


def is_image(p):
    return Path(p).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


HDR = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
       "zscale=t=bt709:m=bt709:r=tv,")


def head(i, inf, fps=None, fmt="yuv420p"):
    """נרמול קלט: קצב פריימים קבוע, מידות זוגיות, המרת HDR מאייפון ל-SDR"""
    hdr = HDR if inf.trc in ("arib-std-b67", "smpte2084") else ""
    return f"[{i}:v]{hdr}fps={fps or inf.fps:g},scale={inf.w}:{inf.h}:flags=bicubic,setsar=1,format={fmt}"


def fit(w, h, mode="cover"):
    if mode == "cover":
        return f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h},setsar=1"
    return f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,pad={w}:{h}:-1:-1,setsar=1"


def esc(path):
    """נתיב בתוך פילטר"""
    s = str(path).replace("\\", "/")
    return "'" + s.replace("'", "'\\\\\\''").replace(":", "\\:") + "'"


# ---------- קובצי פלט והרצה ----------
def skill_name():
    p = Path(sys.argv[0]).resolve()
    return p.parents[1].name if p.parent.name == "scripts" else p.stem


def outpath(args, src, ext=".mp4"):
    out = Path(args.output) if args.output else Path(src).with_name(f"{Path(src).stem}_{skill_name()}{ext}")
    if not args.output:
        args.output = str(out)
    if not out.suffix:
        die("לקובץ הפלט חסרה סיומת, למשל .mp4")
    if args.dry_run:
        return out
    if Path(src).exists() and out.resolve() == Path(src).resolve():
        die("קובץ הפלט זהה למקור. המקור לעולם לא נדרס")
    if out.exists() and not args.overwrite:
        die(f"הקובץ {out} כבר קיים. ניתן להוסיף --overwrite או לבחור שם אחר עם -o")
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def venc(args, out):
    ext = Path(out).suffix.lower()
    if ext == ".webm":
        return ["-c:v", "libvpx-vp9", "-crf", str(args.crf + 10), "-b:v", "0", "-c:a", "libopus"]
    return ["-c:v", "libx264", "-crf", str(args.crf), "-preset", "veryfast" if args.preview else "medium",
            "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]


ALPHA_ENC = ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-c:a", "pcm_s16le"]


def execute(cmd, dry=False, out=None):
    """הרצת ffmpeg. נכתב לקובץ זמני ומקבל את שמו הסופי רק אם הצליח."""
    if dry:
        print(json.dumps({"ffmpeg": [str(c) for c in cmd]}, ensure_ascii=False))
        return
    if out:
        tmp = Path(out).with_name(f".tmp-{os.getpid()}-{Path(out).name}")
        cmd = [tmp if c == out else c for c in cmd]
    r = subprocess.run([str(c) for c in cmd], stderr=subprocess.PIPE, text=True)
    if r.returncode:
        if out:
            tmp.unlink(missing_ok=True)
        die("ffmpeg נכשל:\n" + "\n".join(r.stderr.strip().splitlines()[-12:]))
    if out:
        tmp.replace(out)


def ff(args, inputs, graph, src=None, vmap="[v]", amap=None, dur=None, enc=None, ext=".mp4"):
    """הרצת גרף פילטרים. inputs: נתיב, או רשימה [אפשרויות..., נתיב]"""
    paths = [i if isinstance(i, (list, tuple)) else [i] for i in inputs]
    out = outpath(args, src or paths[0][-1], ext)
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
    for p in paths:
        cmd += [*p[:-1], "-i", p[-1]]
    if getattr(args, "preview", False) and vmap == "[v]":
        graph += ";[v]scale='trunc(iw/4)*2':'trunc(ih/4)*2'[vprev]"
        vmap, dur = "[vprev]", min(dur or 5, 5)
    if len(graph) > 60000 and not args.dry_run:  # מגבלת אורך של שורת הפקודה
        gf = tmpfile(".txt")
        gf.write_text(graph, "utf-8")
        ver = re.search(r"ffmpeg version n?(\d+)", subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout)
        cmd += ["-filter_complex_script" if ver and int(ver[1]) < 7 else "-/filter_complex", gf]
    else:
        cmd += ["-filter_complex", graph]
    if vmap:
        cmd += ["-map", vmap]
    if amap:
        cmd += ["-map", amap]
    if dur:
        cmd += ["-t", f"{dur:.3f}"]
    cmd += (enc or venc(args, out)) + [out]
    execute(cmd, args.dry_run, out)
    if not args.dry_run:
        print(f"הקובץ מוכן: {out}")
    return out


# ---------- עיבוד פריים-אחר-פריים ----------
def frames(path, inf, w=None, h=None, fps=None, start=None, dur=None):
    """מחזיר פריימים כ-numpy BGR"""
    import numpy as np
    w, h = w or inf.w, h or inf.h
    cmd = ["ffmpeg", "-loglevel", "error", "-nostdin"]
    if start:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(path)]
    if dur:
        cmd += ["-t", f"{dur:.3f}"]
    g = head(0, inf, fps, "yuv420p").replace("[0:v]", "")
    cmd += ["-map", "0:v:0", "-vf", g + f",scale={w}:{h}:in_color_matrix=bt709,format=bgr24", "-f", "rawvideo", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    n = w * h * 3
    try:
        while True:
            b = p.stdout.read(n)
            if len(b) < n:
                break
            yield np.frombuffer(b, np.uint8).reshape(h, w, 3)
    finally:
        p.stdout.close()
        if p.poll() is None:
            p.terminate()
        p.wait()


def process(args, src, inf, fn, out_size=None, vf="", alpha=False):
    """fn(frame, i, t) -> frame. השמע המקורי נשמר."""
    out = outpath(args, src, ".mov" if alpha else ".mp4")
    if alpha and out.suffix.lower() != ".mov":
        die("פלט שקוף דורש סיומת .mov")
    w, h = out_size or (inf.w, inf.h)
    if args.dry_run:
        print(json.dumps({"frames": str(src), "size": [w, h], "vf": vf, "fps": inf.fps, "output": str(out)}, ensure_ascii=False))
        return out
    tmp = out.with_name(f".tmp-{os.getpid()}-{out.name}")
    dur = 5 if args.preview else None
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "bgra" if alpha else "bgr24",
           "-s", f"{w}x{h}", "-r", f"{inf.fps:g}", "-i", "-", "-i", str(src), "-map", "0:v", "-map", "1:a?",
           "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=" + ("yuva444p10le" if alpha else "yuv420p")
           + ("," + vf if vf else "") + (",scale='trunc(iw/4)*2':'trunc(ih/4)*2'" if args.preview else "")]
    if dur:
        cmd += ["-t", str(dur)]
    p = subprocess.Popen([*cmd, *(ALPHA_ENC if alpha else venc(args, out)), str(tmp)], stdin=subprocess.PIPE)
    n = 0
    try:
        for i, f in enumerate(frames(src, inf, dur=dur)):
            r = fn(f, i, i / inf.fps)
            p.stdin.write(r.tobytes())
            n += 1
        p.stdin.close()
        if p.wait() or not n:
            die("הקידוד נכשל")
        tmp.replace(out)
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
        tmp.unlink(missing_ok=True)
    print(f"הקובץ מוכן: {out} ({n} פריימים)")
    return out


# ---------- שמע ----------
def audio(path, sr=22050):
    import numpy as np
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-nostdin", "-i", str(path), "-map", "0:a:0", "-ac", "1",
                        "-ar", str(sr), "-f", "f32le", "-"], capture_output=True)
    if r.returncode or not r.stdout:
        die(f"לא ניתן לקרוא שמע מ-{path}")
    return np.frombuffer(r.stdout, np.float32)


def write_wav(path, x, sr=48000):
    import numpy as np, wave
    x = np.clip(np.asarray(x), -1, 1)
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((x * 32767).astype("<i2").tobytes())


def beats(x, sr=22050, lo=70, hi=180):
    """זיהוי קצב: עוצמת התקפות -> טמפו -> מעקב פעימות בתכנות דינמי. מחזיר (bpm, זמנים, עוצמות)"""
    import numpy as np
    hop, n = 512, 2048
    if len(x) < sr * 2:
        die("קטע המוזיקה קצר מדי לזיהוי קצב (נדרשות 2 שניות לפחות)")
    x = np.pad(x, n // 2)
    idx = np.arange(0, len(x) - n, hop)
    win = np.hanning(n).astype(np.float32)
    edges = np.unique(np.geomspace(2, n // 2, 40).astype(int))
    S = np.empty((len(idx), len(edges) - 1), np.float32)
    for k, i in enumerate(idx):
        m = np.abs(np.fft.rfft(x[i:i + n] * win))
        S[k] = np.log1p(np.add.reduceat(m, edges[:-1]) * 10)
    on = np.maximum(0, np.diff(S, axis=0, prepend=S[:1])).sum(1)
    if on.max() <= 0:
        die("לא נמצאו פעימות בקובץ (האם הוא שקט?)")
    fr = sr / hop
    k = int(fr / 2) * 2 + 1
    on = np.maximum(0, on - np.convolve(on, np.ones(k) / k, "same"))
    on /= on.std() + 1e-9
    lags = np.arange(int(fr * 60 / hi), int(fr * 60 / lo) + 1)
    ac = np.array([np.dot(on[:-l], on[l:]) / (len(on) - l) for l in lags])
    pref = np.exp(-0.5 * (np.log2(60 * fr / lags / 120) / 0.8) ** 2)
    j = int(np.argmax(ac * pref))
    per = float(lags[j])
    if 0 < j < len(lags) - 1:
        a, b, c = ac[j - 1:j + 2]
        if a - 2 * b + c:
            per += float(np.clip(0.5 * (a - c) / (a - 2 * b + c), -.5, .5))
    score, back = on.copy(), np.full(len(on), -1)
    d = np.arange(-int(2 * per), -int(per / 2))
    pen = -100 * np.log(-d / per) ** 2
    for i in range(len(on)):
        c = i + d
        ok = c >= 0
        if ok.any():
            v = score[c[ok]] + pen[ok]
            b = int(np.argmax(v))
            if v[b] > 0:
                score[i] += v[b]
                back[i] = c[ok][b]
    tail = max(0, len(on) - int(per))
    i = tail + int(np.argmax(score[tail:]))
    path = []
    while i >= 0:
        path.append(i)
        i = back[i]
    path = np.array(path[::-1])
    st = np.array([on[max(0, q - 2):q + 3].max() for q in path])
    bpm = 60 * fr / np.median(np.diff(path)) if len(path) > 1 else 60 * fr / per
    if len(path) > 4:
        bpm = 60 * fr * (len(path) - 1) / (path[-1] - path[0])
    return float(bpm), path / fr, st / (st.max() + 1e-9)


def silences(path, db=-35, dur=0.5):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-map", "0:a:0", "-af",
                        f"silencedetect=noise={db}dB:d={dur}", "-f", "null", "-"], capture_output=True, text=True)
    if r.returncode:
        die("ניתוח השמע נכשל")
    s = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", r.stderr)]
    e = [float(x) for x in re.findall(r"silence_end: (-?[\d.]+)", r.stderr)]
    return [(max(0, a), e[i] if i < len(e) else None) for i, a in enumerate(s)]


# ---------- תנועת מצלמה ----------
def camera(inf, zoom="1", dx="0", dy="0"):
    """זום ותזוזה חלקים ברמת תת-פיקסל. הביטויים משתמשים ב-T (זמן בשניות). dx/dy ביחידות רוחב/גובה."""
    t = f"(on/{inf.fps:g})"
    z, x, y = (re.sub(r"\bT\b", t, e) for e in (zoom, dx, dy))
    cx, cy = f"W*(0.5+({x}))", f"H*(0.5+({y}))"
    hw, hh = f"W/(2*({z}))", f"H/(2*({z}))"
    L, R, U, D = f"{cx}-{hw}", f"{cx}+{hw}", f"{cy}-{hh}", f"{cy}+{hh}"
    return (f"perspective=x0='{L}':y0='{U}':x1='{R}':y1='{U}':x2='{L}':y2='{D}':x3='{R}':y3='{D}'"
            ":interpolation=cubic:sense=source:eval=frame")


def pulse(ts, decay=0.35):
    """ביטוי שקופץ ל-1 בכל זמן ודועך לאפס"""
    return "+".join(f"between(T,{t:.3f},{t + decay:.3f})*pow(1-(T-{t:.3f})/{decay:g},2)" for t in ts) or "0"


# ---------- כתוביות ----------
def ass_color(rgb, alpha=0):
    return f"&H{alpha:02X}{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}"


def ass_time(t):
    c = max(0, round(t * 100))
    return f"{c // 360000}:{c // 6000 % 60:02d}:{c // 100 % 60:02d}.{c % 100:02d}"


def ass_text(s):
    return s.replace("\\", "⧵").replace("{", "(").replace("}", ")").replace("\n", "\\N")


def ass_file(w, h, styles, events):
    return ("[Script Info]\nScriptType: v4.00+\nWrapStyle: 0\nScaledBorderAndShadow: yes\nYCbCr Matrix: TV.709\n"
            f"PlayResX: {w}\nPlayResY: {h}\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, "
            "SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, "
            "Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            + "\n".join(styles) + "\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
            "Effect, Text\n" + "\n".join(events) + "\n")


def ass_style(name, font, px, col, outline="000000", back="000000", back_a=0x80, bw=0, sh=0, align=2, mv=40, mh=60,
              box=False, bold=True, spacing=0):
    # Encoding=-1: זיהוי אוטומטי של כיוון הטקסט, חיוני לעברית
    return (f"Style: {name},{font},{px},{ass_color(col)},{ass_color(col)},{ass_color(outline)},"
            f"{ass_color(back, back_a)},{-1 if bold else 0},0,0,0,100,100,{spacing},0,{3 if box else 1},{bw:g},{sh:g},"
            f"{align},{mh},{mh},{mv},-1")


def ass_event(a, b, style, text, layer=0):
    return f"Dialogue: {layer},{ass_time(a)},{ass_time(b)},{style},,0,0,0,,{text}"


def ass_filter(path, fontsdir=None):
    return f"ass=filename={esc(path)}:fontsdir={esc(fontsdir or FONTS)}"


def tmpfile(suffix):
    import atexit
    fd, p = tempfile.mkstemp(suffix=suffix, prefix="vkit-")
    os.close(fd)
    if not os.environ.get("VKIT_KEEP_TMP"):
        atexit.register(lambda: os.path.exists(p) and os.unlink(p))
    return Path(p)


def read_subs(path):
    """SRT או JSON -> [{start,end,text,words:[{start,end,word}]}]. חסרות מילים? הזמן מתחלק לפי אורך."""
    raw = Path(path).read_text("utf-8-sig")
    if Path(path).suffix.lower() == ".json":
        segs = json.loads(raw)
        segs = segs["segments"] if isinstance(segs, dict) else segs
    else:
        segs = []
        T = r"(\d+):(\d+):(\d+)[,.](\d+)"
        for blk in re.split(r"\n\s*\n", raw.replace("\r", "").strip()):
            m = re.search(T + r"\s*-->\s*" + T + r"[^\n]*\n(.+)", blk, re.S)
            if m:
                g = m.groups()
                f = lambda q: int(q[0]) * 3600 + int(q[1]) * 60 + int(q[2]) + float("0." + q[3])
                segs.append({"start": f(g[:4]), "end": f(g[4:8]), "text": re.sub(r"<[^>]+>", "", g[8]).strip()})
    if not segs:
        die(f"לא נמצאו כתוביות ב-{path}")
    for s in segs:
        if not s.get("words"):
            s["words"] = split_words(s["text"], s["start"], s["end"])
    return segs


def split_words(text, a, b):
    ws = text.split()
    tot = sum(len(w) + 1 for w in ws) or 1
    out, t = [], a
    for w in ws:
        d = (b - a) * (len(w) + 1) / tot
        out.append({"start": round(t, 3), "end": round(t + d, 3), "word": w})
        t += d
    return out


def write_srt(segs, path):
    f = lambda t: "{:02d}:{:02d}:{:02d},{:03d}".format(*(lambda m: (m // 3600000, m // 60000 % 60, m // 1000 % 60, m % 1000))(round(t * 1000)))
    Path(path).write_text("\n".join(f"{i}\n{f(s['start'])} --> {f(s['end'])}\n{s['text']}\n" for i, s in enumerate(segs, 1)), "utf-8")


# ---------- חיתוך וחיבור ----------
def concat_graph(clips, infs, w, h, fps, with_audio=True, vf="", mode="cover"):
    """clips: [(מספר קלט, התחלה, משך)]. מחזיר גרף שמסתיים ב-[v] וב-[a]"""
    g, lab = [], ""
    for k, (i, s, d) in enumerate(clips):
        hdr = HDR if infs[i].trc in ("arib-std-b67", "smpte2084") else ""
        g.append(f"[{i}:v]trim={s:.3f}:{s + d:.3f},setpts=PTS-STARTPTS,{hdr}fps={fps:g},{fit(w, h, mode)},format=yuv420p{vf},"
                 f"tpad=stop_mode=clone:stop_duration=1,trim=0:{d:.3f},setpts=PTS-STARTPTS[v{k}]")
        lab += f"[v{k}]"
        if with_audio:
            if infs[i].audio:
                fade = min(.01, d / 4)
                g.append(f"[{i}:a]atrim={s:.3f}:{s + d:.3f},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
                         f"apad,atrim=0:{d:.3f},afade=t=in:d={fade:g},afade=t=out:st={d - fade:.3f}:d={fade:g}[a{k}]")
            else:
                g.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{d:.3f}[a{k}]")
            lab += f"[a{k}]"
    g.append(f"{lab}concat=n={len(clips)}:v=1:a={int(with_audio)}[v]" + ("[a]" if with_audio else ""))
    return ";".join(g)


def interest(path, inf, step=0.5):
    """ציון עניין לכל חצי שנייה: תנועה, חדות, חשיפה ועוצמת שמע"""
    import numpy as np
    h = 180
    w = max(2, round(inf.w * h / inf.h / 2) * 2)
    fr = 4
    prev, mot, shp, exp = None, [], [], []
    for f in frames(path, inf, w, h, fr):
        g = f.mean(2)
        mot.append(0 if prev is None else np.abs(g - prev).mean())
        shp.append(np.abs(np.diff(g, axis=1)).mean() + np.abs(np.diff(g, axis=0)).mean())
        exp.append(1 - abs(g.mean() - 118) / 137)
        prev = g
    k = max(1, round(step * fr))
    agg = lambda a: np.array([np.mean(a[i:i + k]) for i in range(0, len(a), k)])
    nrm = lambda a: (a - a.min()) / (np.ptp(a) + 1e-6)
    if not mot:
        die(f"לא ניתן לקרוא פריימים מ-{path}")
    m, s, e = map(agg, (mot, shp, exp))
    m = np.minimum(m, np.percentile(m, 95) + 1e-6)
    sc = nrm(m) + .7 * nrm(s) + .4 * e
    if inf.audio:
        a = audio(path, 8000)
        n = int(8000 * step)
        r = np.array([np.sqrt(np.mean(a[i:i + n] ** 2)) for i in range(0, len(a), n)])
        r = np.pad(r, (0, max(0, len(sc) - len(r))))[:len(sc)]
        sc = sc + .8 * nrm(r)
    return sc


# ---------- מעקב ----------
def bbox(s):
    try:
        v = [float(x) for x in s.split(",")]
        assert len(v) == 4 and v[2] > 0 and v[3] > 0
        return v
    except (ValueError, AssertionError):
        raise argparse.ArgumentTypeError("אזור בפורמט x,y,w,h (בפיקסלים, או 0-1 באחוזים מהפריים)")


def abs_box(b, w, h):
    return [b[0] * w, b[1] * h, b[2] * w, b[3] * h] if max(b) <= 1 else list(b)


COCO = ("person bicycle car motorcycle airplane bus train truck boat traffic_light fire_hydrant stop_sign parking_meter "
        "bench bird cat dog horse sheep cow elephant bear zebra giraffe backpack umbrella handbag tie suitcase frisbee "
        "skis snowboard sports_ball kite baseball_bat baseball_glove skateboard surfboard tennis_racket bottle wine_glass "
        "cup fork knife spoon bowl banana apple sandwich orange broccoli carrot hot_dog pizza donut cake chair couch "
        "potted_plant bed dining_table toilet tv laptop mouse remote keyboard cell_phone microwave oven toaster sink "
        "refrigerator book clock vase scissors teddy_bear hair_drier toothbrush").split()


class Detector:
    """YOLOX-S: זיהוי 80 סוגי אובייקטים"""
    def __init__(s, cls, conf=0.35):
        if cls not in COCO:
            die(f"סוג לא מוכר: {cls}. האפשרויות: {', '.join(COCO)}")
        ort = need("onnxruntime")
        s.c, s.conf = COCO.index(cls), conf
        s.net = ort.InferenceSession(str(model("yolox_s.onnx")), providers=["CPUExecutionProvider"])

    def __call__(s, f):
        import cv2, numpy as np
        h, w = f.shape[:2]
        r = min(640 / h, 640 / w)
        img = np.full((640, 640, 3), 114, np.uint8)
        rs = cv2.resize(f, (max(1, int(w * r)), max(1, int(h * r))))
        img[:rs.shape[0], :rs.shape[1]] = rs
        o = s.net.run(None, {s.net.get_inputs()[0].name: img.transpose(2, 0, 1)[None].astype(np.float32)})[0][0]
        g = np.concatenate([np.concatenate([np.stack(np.meshgrid(np.arange(640 // q), np.arange(640 // q)), -1).reshape(-1, 2),
                                            np.full((640 // q * (640 // q), 1), q)], 1) for q in (8, 16, 32)])
        sc = o[:, 4] * o[:, 5 + s.c]
        k = sc > s.conf
        o, g, sc = o[k], g[k], sc[k]
        c = (o[:, :2] + g[:, :2]) * g[:, 2:]
        wh = np.exp(o[:, 2:4]) * g[:, 2:]
        bx = np.concatenate([(c - wh / 2) / r, wh / r], 1)
        keep = np.array(cv2.dnn.NMSBoxes(bx.tolist(), sc.tolist(), s.conf, .5)).flatten().astype(int) if len(bx) else []
        return [(bx[i].tolist(), float(sc[i])) for i in keep]


class FaceFinder:
    def __init__(s, w, h, conf=0.6):
        cv2 = need("cv2")
        s.k = min(1, 960 / max(w, h))
        s.size = (max(1, round(w * s.k)), max(1, round(h * s.k)))
        s.net = cv2.FaceDetectorYN.create(str(model("face_detection_yunet_2023mar.onnx")), "", s.size, conf)

    def __call__(s, f):
        import cv2
        _, r = s.net.detect(cv2.resize(f, s.size))
        return [] if r is None else [((q[:4] / s.k).tolist(), float(q[-1])) for q in r]


def smooth(a, sigma):
    import numpy as np
    a = np.asarray(a, float)
    if sigma <= 0 or len(a) < 3:
        return a
    r = int(3 * sigma) + 1
    k = np.exp(-.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    return np.convolve(np.pad(a, r, "edge"), k / k.sum(), "valid")


def fill_gaps(boxes):
    """השלמת פריימים חסרים באינטרפולציה. boxes: רשימת [x,y,w,h] או None"""
    import numpy as np
    ok = [i for i, b in enumerate(boxes) if b is not None]
    if not ok:
        return None
    return np.stack([np.interp(np.arange(len(boxes)), ok, [boxes[i][k] for i in ok]) for k in range(4)], 1)


# ---------- תלת-ממד ----------
def render3d(args, spec, src=None, back=None):
    """רינדור סצנת three.js דרך Chromium. בלי back: פלט שקוף (mov) או על צבע רקע."""
    out = Path(args.output or f"{skill_name()}.mov")
    args.output = str(out)
    if spec.get("transparent") and out.suffix.lower() != ".mov" and not back:
        die("פלט שקוף דורש סיומת .mov")
    out = outpath(args, src or "scene")
    spec["duration"] = min(spec["duration"], 5) if args.preview else spec["duration"]
    if args.preview:
        spec["width"], spec["height"] = spec["width"] // 4 * 2, spec["height"] // 4 * 2
    if args.dry_run:
        print(json.dumps({"scene": spec, "back": back and str(back), "output": str(out)}, ensure_ascii=False))
        return out
    if not shutil.which("node"):
        die("חסר Node.js. יש להריץ את /video-setup")
    sp = tmpfile(".json")
    sp.write_text(json.dumps(spec, ensure_ascii=False), "utf-8")
    tmp = out.with_name(f".tmp-{os.getpid()}-{out.name}")
    w, h, fps = spec["width"], spec["height"], spec["fps"]
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-f", "image2pipe", "-c:v", "png", "-r", str(fps), "-i", "-"]
    if back:
        bi = video_info(back)
        cmd += ["-i", str(back)] if not is_image(back) else ["-loop", "1", "-i", str(back)]
        bg = head(1, bi, fps) + "," + fit(w, h)
        cmd += ["-filter_complex", f"{bg}[b];[b][0:v]overlay=format=auto:eof_action=pass[v]", "-map", "[v]", "-map", "1:a?"]
        cmd += ["-t", f"{spec['duration'] if is_image(back) or args.preview or not bi.dur else bi.dur:.3f}"]
    enc = ALPHA_ENC if spec.get("transparent") and not back else venc(args, out)
    env = dict(os.environ, NODE_PATH=subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip())
    n = subprocess.Popen(["node", str(LIB / "web" / "render3d.cjs"), str(sp)], stdout=subprocess.PIPE, env=env)
    f = subprocess.Popen([*cmd, *enc, str(tmp)], stdin=n.stdout)
    n.stdout.close()
    rf, rn = f.wait(), n.wait()
    if rf or rn:
        tmp.unlink(missing_ok=True)
        die("רינדור התלת-ממד נכשל")
    tmp.replace(out)
    print(f"הקובץ מוכן: {out}")
    return out


def parser3d(desc, dur=4.0):
    ap = parser(desc, inp=None)
    ap.add_argument("--size", type=size, default="1080x1920", help="גודל הפריים")
    ap.add_argument("--fps", type=int, default=30, help="פריימים לשנייה")
    ap.add_argument("--duration", type=positive, default=dur, help="משך בשניות")
    ap.add_argument("--bg", default="transparent", help="רקע: transparent (קובץ mov שקוף) או צבע RRGGBB")
    ap.add_argument("--over", help="וידאו או תמונה שהאנימציה תורכב מעליהם")
    return ap


def spec3d(a, **kw):
    tr = a.bg == "transparent"
    if tr and not a.over and a.output and Path(a.output).suffix.lower() != ".mov":
        die("רקע שקוף דורש פלט .mov, או לבחור --bg צבע")
    if not a.output:
        a.output = f"{skill_name()}{'.mov' if tr and not a.over else '.mp4'}"
    return dict(width=a.size[0], height=a.size[1], fps=a.fps, duration=a.duration, transparent=tr or bool(a.over),
                bg=None if tr or a.over else "#" + color(a.bg), **kw)
