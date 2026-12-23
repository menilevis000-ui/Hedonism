---
name: speed-ramp
description: Speed ramping with smooth easing, optical-flow slow motion, motion blur and audio that bends with the picture. Use for speed ramps, slow motion, velocity edits.
argument-hint: "<video> [time:speed keys or preset]"
---

# speed-ramp

`CMD` below stands for `python3 "${CLAUDE_SKILL_DIR}/../vfx-toolkit/vfx.py"`.

```bash
CMD speed-ramp --input clip.mp4 --ramp 0:2,1.2:0.3,2.0:0.3,2.8:2
CMD speed-ramp --input clip.mp4 --preset hero --around 1.6 --sound ramp+fx
```

## Workflow

1. Work out the inputs from the request: `$ARGUMENTS`. Ask only for what cannot be inferred (usually just the file).
2. Run the command **without** `--final`. It makes a short half-size preview and a sheet of 8 frames in `vfx-output/`.
3. Open the sheet with Read and check it against the "Check" list below. Fix and repeat until it is right. Show the user the preview.
4. Run the same command with `--final`. Report the output path, size and any `note:` lines the tool printed.

Read [the toolkit guide](../vfx-toolkit/SKILL.md) for options shared by all commands (size, frame rate, quality, codec, framing) and for installation. Run `CMD --help` for every option. Never replace a refused effect with something else and call it by the original name: tell the user what the tool said and what footage would make it work.

## Options

- `--ramp "time:speed,..."` in source seconds; the change between keys is eased. Or `--preset hero|punch|in-out`, with `--around` for the key moment.
- `--interpolate flow` (default), `blend`, or `none`. `--blur 0-1` on fast parts. `--sound ramp|mute|ramp+fx`.
- Find the action first with `CMD highlights --input clip.mp4`.

## Check

The slow part lands on the action, and there is no smearing around hands, faces or spinning objects (if there is, use a higher speed or `--interpolate blend`).

## Limits

Interpolated frames are estimates. 25-30 fps footage holds to about 0.5x, 50-60 fps to 0.3x, 100-120 fps to 0.2x. The tool prints a note when it has too few real frames.
