---
name: venue-transform
description: Turn an empty venue into the event: aligned before/after reveal from real footage, or tracked screen content, light beams, colour wash and haze added to an empty room. Use for venue transformation, before and after.
argument-hint: "<empty venue> <finished venue> | <empty venue> [screens, lights]"
---

# venue-transform

`CMD` below stands for `python3 "${CLAUDE_SKILL_DIR}/../vfx-toolkit/vfx.py"`.

```bash
CMD venue-transform --input empty.mp4 --after ready.jpg --style wipe --at 1.5
CMD venue-transform --input hall.mp4 --wash "#ff3a20" --beam 0.2,0.02,20,#ff7030 --beam 0.8,0.02,-20,#ff3060 --screen "0.3,0.2 0.7,0.2 0.7,0.45 0.3,0.45=loop.mp4"
```

## Workflow

1. Work out the inputs from the request: `$ARGUMENTS`. Ask only for what cannot be inferred (usually just the file).
2. Run the command **without** `--final`. It makes a short half-size preview and a sheet of 8 frames in `vfx-output/`.
3. Open the sheet with Read and check it against the "Check" list below. Fix and repeat until it is right. Show the user the preview.
4. Run the same command with `--final`. Report the output path, size and any `note:` lines the tool printed.

Read [the toolkit guide](../vfx-toolkit/SKILL.md) for options shared by all commands (size, frame rate, quality, codec, framing) and for installation. Run `CMD --help` for every option. Never replace a refused effect with something else and call it by the original name: tell the user what the tool said and what footage would make it work.

## Options

**Before/after** (`--after`): both shots are aligned automatically, then revealed with `--style wipe|iris|tiles|ink|particles`. If alignment is refused, give matching points: `--points "x,y>x,y ..."` (before>after, at least 4).

**Dress** (no `--after`): `--screen "QUAD=FILE"`, `--beam x,y,angle,#hex`, `--wash`, `--dim`, `--haze`. Find coordinates with `CMD still clip.mp4 --out vfx-output/grid.png`. Use `--static` for a locked-off camera.

`--at` and `--duration` set the timing; `--length` applies to photos.

## Check

Fixed architecture (door frames, ceiling lines) does not jump at the reveal, screens sit exactly in their frames, and beams start at real fixtures.

## Limits

Before and after must be shot from nearly the same position. This command never invents tables, stages or decoration; that takes a real 'after' image, a 3D model, or a generative service the user chooses. Added lights do not cast real shadows.
