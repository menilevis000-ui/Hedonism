---
name: 3d-text-track
description: Put extruded 3D text or a logo on a real surface in a video, locked to it as the camera moves. Use for 3D text tracking, tracked titles, text on a wall, stage, floor or screen.
argument-hint: "<video> <text or logo> [where] [material]"
---

# 3d-text-track

`CMD` below stands for `python3 "${CLAUDE_SKILL_DIR}/../vfx-toolkit/vfx.py"`.

```bash
CMD text-track --input clip.mp4 --text "OPENING\nNIGHT" --region 0.2,0.4,0.6,0.2 --material gold
CMD text-track --input clip.mp4 --logo logo.png --quad "0.25,0.27 0.80,0.32 0.80,0.60 0.25,0.61" --offset 0,-0.3
CMD text-track --input crowd.mp4 --text "ערב השקה" --region 0.1,0.3,0.8,0.3 --subject-in-front
```

## Workflow

1. Work out the inputs from the request: `$ARGUMENTS`. Ask only for what cannot be inferred (usually just the file).
2. Run the command **without** `--final`. It makes a short half-size preview and a sheet of 8 frames in `vfx-output/`.
3. Open the sheet with Read and check it against the "Check" list below. Fix and repeat until it is right. Show the user the preview.
4. Run the same command with `--final`. Report the output path, size and any `note:` lines the tool printed.

Read [the toolkit guide](../vfx-toolkit/SKILL.md) for options shared by all commands (size, frame rate, quality, codec, framing) and for installation. Run `CMD --help` for every option. Never replace a refused effect with something else and call it by the original name: tell the user what the tool said and what footage would make it work.

## Options

First choose where to track. Save a frame with a coordinate grid and read it:

```bash
CMD still clip.mp4 --at 1.0 --out vfx-output/grid.png
```

- `--quad` takes four corners of a real rectangle (screen, sign, door, stage front), clockwise from top left. It gives true perspective. Prefer it.
- `--region` takes `x,y,w,h` of a detailed area that faces the camera. Perspective is then relative to that view.
- `--ref` is the time the coordinates were read at. The tracked area must be detailed; the text itself can sit elsewhere on the same plane with `--offset`.
- Look: `--material matte|gold|chrome|neon`, `--color`, `--height`, `--depth`, `--shadow`, `--intro rise|flip|drop|none`, `--in`, `--out`, `--font-file`.
- People passing in front: `--matte mask.mp4` (exact), or `--subject-in-front` (automatic, needs the `matte` model, edges can flicker).

## Check

The text keeps its position on the surface in every frame, perspective matches, spelling and reading direction are right, and the shadow falls the right way.

## Limits

The surface must be flat, textured and visible. Plain walls, reflections and moving screens cannot be tracked; the tool reports the seconds where tracking holds. It tracks one plane, not the whole room.
