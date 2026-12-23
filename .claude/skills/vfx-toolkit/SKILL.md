---
name: vfx-toolkit
description: Shared engine, installation and common options for the video VFX commands (3d-text-track, logo-animation, bullet-time, mask-transition, venue-transform, blueprint-to-reality, speed-ramp, beat-sync, cinematic-grade, highlight-select, sound-design, auto-reel). Use to install or check dependencies, or to combine several effects in one video.
argument-hint: "[setup | doctor | selftest]"
---

# VFX toolkit

`CMD` stands for `python3 "${CLAUDE_SKILL_DIR}/../vfx-toolkit/vfx.py"`.

| Command | Does | Engine |
|---|---|---|
| `/3d-text-track` | 3D text or logo locked to a surface | OpenCV, Three.js |
| `/logo-animation` | Logo reveal, optional transparency | Remotion, Three.js |
| `/bullet-time` | Frozen moment with a moving camera | MiDaS, U²-Net, Three.js, optical flow |
| `/mask-transition` | Nine mask and motion transitions | OpenCV |
| `/venue-transform` | Before/after reveal, or added light and screens | OpenCV |
| `/blueprint-to-reality` | Drawing becomes the real shot | OpenCV |
| `/speed-ramp` | Eased speed changes | Optical flow |
| `/beat-sync` | Cuts on the beat | SciPy, FFmpeg |
| `/cinematic-grade` | Colour looks and LUTs | FFmpeg |
| `/highlight-select` | Ranked moments | OpenCV |
| `/sound-design` | Effects, music, loudness | SciPy, FFmpeg |
| `/auto-reel` | Finished reel | all of the above |

## Install

```bash
CMD doctor                                  # what is present, and which effects need it
CMD setup                                   # Python and Node packages (Node part is about 300 MB, inside this folder)
CMD setup --models depth matte matte-human  # optional, for bullet-time and --subject-in-front
CMD selftest                                # every effect on synthetic clips
```

| Dependency | Needed for |
|---|---|
| FFmpeg 5+ with ffprobe | everything; install it with the system package manager |
| Python 3.10+: NumPy, SciPy, OpenCV | everything |
| ONNX Runtime, plus models | automatic depth and subject masks only |
| Node.js 20+, Three.js, Remotion, Chromium | 3D text, logos, bullet time, reel titles |

Ask before running `setup` on the user's own computer: it installs packages and downloads models. If Chromium is missing, run `npx playwright-core install chromium` in this folder or set `VFX_CHROMIUM` to a Chrome binary.

Licences: Remotion is free for individuals and small companies, and larger companies need a paid licence (remotion.dev/license). MiDaS is MIT; U²-Net is Apache-2.0. The video files stay on the machine.

## Options shared by every command

| Option | Values |
|---|---|
| `--size` | `reel` 1080x1920 (default), `4k` 2160x3840, `720p`, `portrait` 4:5, `square`, `landscape`, or `WxH` |
| `--fps` | `source` (default) or a number |
| `--quality` | `draft`, `standard`, `high` (default), `master` |
| `--codec` | `h264` (default, for Instagram), `hevc` 10-bit, `prores` for editing |
| `--fit`, `--focus x,y` | how other shapes fill the frame: `crop` around the focus point, `pad`, `blur` |
| `--out-dir`, `--name` | default `vfx-output/`; existing files are never overwritten, a new version number is used |
| `--preview-seconds`, `--final` | preview is the default; `--final` also makes the preview first if these exact settings have none |
| `--config file.json` | any options as JSON, for example `{"text": "HELLO", "size": "4k"}` |
| `--seed` | same seed, same random pattern |

Coordinates are 0-1 from the top left of the **output** frame. `CMD still clip.mp4 --at 1 --out vfx-output/grid.png` draws a grid to read them from. `CMD info files...` prints size, frame rate and length.

## Rules

- Source files are only read; every render checks that they did not change. Never move, rename or re-encode them.
- Preview, look, then final. Do not report success from the exit code alone: read the sheet.
- Exit code 3 means a missing dependency, 4 means the footage cannot support the effect. Pass on the reason and what would fix it. Do not fake the effect.
- Do not add decoration (confetti, text, flares) the user did not ask for.
- You can inspect frames but not hear sound. Say so when sound matters.
- 4K and 50/60 fps finals are slow on a CPU (a 2.6 s 4K HEVC grade took 3 minutes on 4 cores). Settle the look at the default size first.

## Combining effects

Each command writes a normal video, so its output can be the input of the next. Use `--codec prores` for intermediate files. Good order: speed ramp, bullet time or tracked text on single shots, then `/auto-reel --order given`, or transitions, then grade, then sound. Grade once, and before adding logos and text, so brand colours stay exact.
