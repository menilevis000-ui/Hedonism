#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

def build_parser():
    ap = v.parser("תמלול אוטומטי של דיבור לכתוביות SRT ו-JSON", inp_help="קובץ וידאו או שמע", video=False)
    ap.add_argument("--lang", default="he", help="שפת הדיבור: he, en, ar, ru... (auto לזיהוי אוטומטי)")
    ap.add_argument("--model", choices=["tiny", "base", "small", "medium", "turbo"], default="turbo", help="גודל המודל. turbo: הכי מדויק ביחס למהירות (הורדה חד-פעמית)")
    ap.add_argument("--max-words", type=int, default=7, help="מספר מילים מרבי בכל כתובית")
    ap.add_argument("--translate", action="store_true", help="תרגום לאנגלית במקום תמלול (לא זמין במודל turbo)")
    return ap


def group(segs, n):
    out = []
    for s in segs:
        ws = v.split_words(s["text"], s["start"], s["end"])
        parts = max(1, -(-len(ws) // n))
        size = -(-len(ws) // parts) if ws else 0
        for k in range(0, len(ws), size or 1):
            c = ws[k:k + size]
            out.append({"start": c[0]["start"], "end": c[-1]["end"], "text": " ".join(q["word"] for q in c), "words": c})
    return out


def main(a):
    import json, os
    if a.max_words < 1:
        v.die("--max-words חייב להיות 1 לפחות")
    if a.translate and a.model == "turbo":
        v.die("תרגום אינו נתמך במודל turbo. יש להוסיף --model medium או small")
    if not v.probe(a.input).audio:
        v.die("אין שמע בקובץ")
    out = v.outpath(a, a.input, ".srt")
    if a.dry_run:
        return print(json.dumps({"transcribe": a.input, "lang": a.lang, "model": a.model, "output": str(out)}, ensure_ascii=False))
    so, np = v.need("sherpa_onnx", "numpy")
    d = v.whisper(a.model)
    f = lambda p: str(next(d.glob(p)))
    x = v.audio(a.input, 16000)
    th = min(8, os.cpu_count() or 2)
    rec = so.OfflineRecognizer.from_whisper(encoder=f("*encoder.int8.onnx"), decoder=f("*decoder.int8.onnx"), tokens=f("*tokens.txt"),
                                            language="" if a.lang == "auto" else a.lang, task="translate" if a.translate else "transcribe", num_threads=th)
    c = so.VadModelConfig()
    c.silero_vad.model = str(v.model("silero_vad.onnx"))
    c.silero_vad.min_silence_duration, c.silero_vad.max_speech_duration, c.silero_vad.threshold = .3, 12, .45
    c.sample_rate = 16000
    vad = so.VoiceActivityDetector(c, buffer_size_in_seconds=60)
    segs = []

    def drain():
        while not vad.empty():
            s = vad.front
            smp, t0 = np.array(s.samples, np.float32), s.start / 16000
            vad.pop()
            st = rec.create_stream()
            st.accept_waveform(16000, smp)
            rec.decode_stream(st)
            txt = st.result.text.strip()
            if txt:
                segs.append({"start": round(t0, 3), "end": round(t0 + len(smp) / 16000, 3), "text": txt})
                print(f"[{t0:6.1f}] {txt}", file=sys.stderr)
    for k in range(0, len(x) - 511, 512):
        vad.accept_waveform(x[k:k + 512])
        drain()
    vad.flush()
    drain()
    if not segs:
        v.die("לא זוהה דיבור בקובץ")
    segs = group(segs, a.max_words)
    v.write_srt(segs, out)
    js = out.with_suffix(".json")
    js.write_text(json.dumps({"language": a.lang, "segments": segs}, ensure_ascii=False, indent=1), "utf-8")
    print(f"נוצרו {len(segs)} כתוביות: {out}\nתזמון לפי מילים: {js}\nמומלץ לעבור על הטקסט ולתקן טעויות לפני הצריבה.")


if __name__ == "__main__":
    main(build_parser().parse_args())
