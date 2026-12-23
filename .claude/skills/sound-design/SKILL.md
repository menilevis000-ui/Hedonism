---
name: sound-design
description: Add synthesised whooshes, impacts, risers and other effects on cues, a music bed with ducking, and social-media loudness. Use for sound design, SFX and audio mixing on a video.
argument-hint: "<video> [cues] [music]"
---

# sound-design

`CMD` below stands for `python3 "${CLAUDE_SKILL_DIR}/../vfx-toolkit/vfx.py"`.

```bash
CMD sound-design --input reel.mp4 --cues "riser@2.0,impact@2.0:gain=-4,whoosh@5.1" --music track.mp3
CMD sound-design --input talk.mp4 --music bed.mp3 --music-db -16 --duck 10
CMD sound-design --input reel.mp4 --auto
```

## Workflow

1. Work out the inputs from the request: `$ARGUMENTS`. Ask only for what cannot be inferred (usually just the file).
2. Run the command **without** `--final`. It makes a short half-size preview and a sheet of 8 frames in `vfx-output/`.
3. Open the sheet with Read and check it against the "Check" list below. Fix and repeat until it is right. Show the user the preview.
4. Run the same command with `--final`. Report the output path, size and any `note:` lines the tool printed.

Read [the toolkit guide](../vfx-toolkit/SKILL.md) for options shared by all commands (size, frame rate, quality, codec, framing) and for installation. Run `CMD --help` for every option. Never replace a refused effect with something else and call it by the original name: tell the user what the tool said and what footage would make it work.

## Options

- Cue: `kind@time[:gain=dB][:dur=seconds]`. Kinds: whoosh, riser, impact, subdrop, shimmer, tick, hum, reverse, glitch, boom. The time is where the sound lands; risers and whooshes start earlier by themselves.
- `--auto` places whooshes on cuts and hits on strong movement. Check the printed list and turn it into `--cues` to adjust.
- `--original-db` (-100 removes the clip's sound), `--music-db`, `--music-start`, `--duck`, `--fx-db`, `--lufs`.

## Check

Cue times match the picture (read the frames at those times). You cannot hear the result: say so, and ask the user to listen before publishing.

## Limits

Effects are synthesised, so they are free of licensing limits but are not recorded samples. The tool has no music library and does not generate music. Ducking follows loudness, not speech recognition.
