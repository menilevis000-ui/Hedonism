#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "video-setup" / "lib"))
import vlib as v

P = {"reels": (1080, 1920, 30, 8000), "tiktok": (1080, 1920, 30, 8000), "shorts": (1080, 1920, 30, 10000), "story": (1080, 1920, 30, 6000),
     "youtube": (1920, 1080, None, 14000), "youtube4k": (3840, 2160, None, 45000), "square": (1080, 1080, 30, 6000), "portrait": (1080, 1350, 30, 6000),
     "whatsapp": (720, 1280, 30, 2500)}


def build_parser():
    ap = v.parser("ייצוא מותאם לכל רשת: רילס, טיקטוק, יוטיוב, וואטסאפ ועוד")
    ap.add_argument("--for", dest="target", choices=[*P, "gif"], default="reels", help="היעד")
    ap.add_argument("--fit", choices=["blur", "cover", "pad"], default="blur", help="התאמת יחס: רקע מטושטש (blur), חיתוך (cover), שוליים שחורים (pad)")
    ap.add_argument("--max-mb", type=v.positive, help="גודל קובץ מרבי במגה-בייט")
    ap.add_argument("--no-loudness", action="store_true", help="ללא איזון עוצמת השמע")
    return ap


def main(a):
    i = v.video_info(a.input)
    if a.target == "gif":
        a.preview = False
        w = min(480, i.w)
        return v.ff(a, [a.input], v.head(0, i, 12) + f",scale={w}:-1:flags=lanczos,split[p][q];[p]palettegen=stats_mode=diff[r];[q][r]paletteuse=dither=bayer[v]", enc=["-loop", "0"], ext=".gif")
    w, h, fps, br = P[a.target]
    if a.target == "whatsapp" and i.w > i.h:
        w, h = h, w
    n = v.head(0, i, fps)
    if a.fit == "blur" and abs(i.w / i.h - w / h) > .01:
        g = (n + f",split[p][q];[p]scale={w // 8 * 2}:{h // 8 * 2}:force_original_aspect_ratio=increase,crop={w // 8 * 2}:{h // 8 * 2},gblur=sigma=12,"
             f"eq=brightness=-0.12,scale={w}:{h}[b];[q]scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos[f];[b][f]overlay=(W-w)/2:(H-h)/2,setsar=1[v]")
    else:
        g = n + "," + v.fit(w, h, "cover" if a.fit == "blur" else a.fit) + "[v]"
    am = "0:a?"
    if i.audio and not a.no_loudness:
        g, am = g + ";[0:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]", "[a]"
    ab = 128
    if a.max_mb:
        br = min(br, int(a.max_mb * 8000 * .93 / max(i.dur, 1)) - ab)
        if br < 150:
            v.die(f"אי אפשר לדחוס {i.dur:.0f} שניות ל-{a.max_mb:g} מגה-בייט באיכות סבירה")
    e = ["-c:v", "libx264", "-preset", "veryfast" if a.preview else "slow", "-profile:v", "high", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
    e += (["-b:v", f"{br}k"] if a.max_mb else ["-crf", str(a.crf)]) + ["-maxrate", f"{br}k", "-bufsize", f"{br if a.max_mb else 2 * br}k", "-c:a", "aac", "-b:a", f"{ab if a.max_mb else 192}k", "-movflags", "+faststart"]
    v.ff(a, [a.input], g, amap=am, enc=e)


if __name__ == "__main__":
    main(build_parser().parse_args())
