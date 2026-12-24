---
name: bullet-time
description: Freeze a moment and move the camera around it, from one clip or photo (depth-based 2.5D) or from several real cameras. Use for bullet time, frozen moment, Matrix effect, 3D photo.
argument-hint: "<clip or photo> [freeze time] | <cam1 cam2 cam3 ...>"
---

# bullet-time

`CMD` below stands for `python3 "${CLAUDE_SKILL_DIR}/../vfx-toolkit/vfx.py"`.

```bash
CMD bullet-time --input clip.mp4 --freeze 1.4 --hold 3 --angle 10
CMD bullet-time --input stage.jpg --no-layers --angle 9
CMD bullet-time --input cam1.mp4 cam2.mp4 cam3.mp4 cam4.mp4 --freeze-times 3.20,3.24,3.18,3.21
```

## Workflow

1. Work out the inputs from the request: `$ARGUMENTS`. Ask only for what cannot be inferred (usually just the file).
2. Run the command **without** `--final`. It makes a short half-size preview and a sheet of 8 frames in `vfx-output/`.
3. Open the sheet with Read and check it against the "Check" list below. Fix and repeat until it is right. Show the user the preview.
4. Run the same command with `--final`. Report the output path, size and any `note:` lines the tool printed.

Read [the toolkit guide](../vfx-toolkit/SKILL.md) for options shared by all commands (size, frame rate, quality, codec, framing) and for installation. Run `CMD --help` for every option. Never replace a refused effect with something else and call it by the original name: tell the user what the tool said and what footage would make it work.

## Options

- **One clip or photo (parallax):** depth is estimated with MiDaS, the subject is separated with U²-Net, and a Three.js camera moves through the result. Models: `CMD setup --models depth matte`. Use `--human` for people (`matte-human` model), or supply `--depth` / `--matte`.
- For signs and lettering: `--matte`, `--depth` (flat grey per plane keeps letters straight) and `--plate` (clean background; with `--plate-margin` when it continues past the frame) give a far better result than the estimates. `--keep left|right` stops the push-in from cropping the side where a name begins.
- **Several cameras (multicam):** real views, with optical flow in between. This is genuine bullet time. Give the cameras in order around the subject.
- `--freeze`, `--hold`, `--angle` (default 9, max 22; the picture is pushed in automatically to hide its edges, so wider angles crop more), `--tilt`, `--push`, `--relief`, `--no-layers` for walls and stages without a clear subject.
- **Wider orbit from one photo:** possible only by modelling the scene by hand in Three.js. Offer that as separate custom work, not as this command.

## Check

No torn edges or doubled outlines around the subject, straight lines stay straight, and there is no jump where the freeze starts and ends.

## Limits

Parallax is a re-projection of one frame, not a 3D reconstruction. Areas hidden behind the subject are filled in. Tell the user this. Multicam needs three or more cameras about 5-10 degrees apart and refuses views it cannot match.
