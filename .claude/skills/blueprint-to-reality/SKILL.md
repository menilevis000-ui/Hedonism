---
name: blueprint-to-reality
description: A technical blueprint draws itself line by line and becomes the real venue, stage or product. Use for blueprint to reality, sketch to real, plan to finished event.
argument-hint: "<finished shot> [real plan]"
---

# blueprint-to-reality

`CMD` below stands for `python3 "${CLAUDE_SKILL_DIR}/../vfx-toolkit/vfx.py"`.

```bash
CMD blueprint --input venue.mp4 --draw 2.2 --reveal 1.4
CMD blueprint --input stage.jpg --plan drawing.png --points "0.1,0.2>0.12,0.22 0.9,0.2>0.88,0.21 0.9,0.8>0.9,0.79 0.1,0.8>0.1,0.8"
```

## Workflow

1. Work out the inputs from the request: `$ARGUMENTS`. Ask only for what cannot be inferred (usually just the file).
2. Run the command **without** `--final`. It makes a short half-size preview and a sheet of 8 frames in `vfx-output/`.
3. Open the sheet with Read and check it against the "Check" list below. Fix and repeat until it is right. Show the user the preview.
4. Run the same command with `--final`. Report the output path, size and any `note:` lines the tool printed.

Read [the toolkit guide](../vfx-toolkit/SKILL.md) for options shared by all commands (size, frame rate, quality, codec, framing) and for installation. Run `CMD --help` for every option. Never replace a refused effect with something else and call it by the original name: tell the user what the tool said and what footage would make it work.

## Options

- Without `--plan` the lines are traced from the first frame, so they match the shot exactly. With `--plan` the user's own drawing is used; it must show the same viewpoint, aligned with `--points`.
- `--detail 0-1`, `--draw`, `--pause`, `--reveal`, `--style wipe|iris|ink|tiles`, `--direction up|down|left|right`, `--paper`, `--ink`, `--no-grid`, `--length` for photos.
- Pick a sharp, well-lit first frame with `--start`.

## Check

The main shapes are recognisable in the drawing, noise specks are few (lower `--detail`), and lines sit on the real edges during the reveal.

## Limits

A traced drawing is a visual effect, not a measured plan. Do not add dimensions or labels the user did not supply. A top-down floor plan cannot be turned into a perspective shot by this command.
