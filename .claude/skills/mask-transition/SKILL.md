---
name: mask-transition
description: Cut between two shots through a mask: logo or text shape, iris, wipe, ink, tiles, particles, whip pan, zoom or a custom matte. Use for mask transitions and creative transitions.
argument-hint: "<clip A> <clip B> [style]"
---

# mask-transition

`CMD` below stands for `python3 "${CLAUDE_SKILL_DIR}/../vfx-toolkit/vfx.py"`.

```bash
CMD mask-transition --input a.mp4 b.mp4 --style shape --shape logo.png --at 3.2
CMD mask-transition --input a.mp4 b.mp4 --style shape --shape "text:2026" --duration 1.2
CMD mask-transition --input a.mp4 b.mp4 --style particles --angle 20 --duration 2
```

## Workflow

1. Work out the inputs from the request: `$ARGUMENTS`. Ask only for what cannot be inferred (usually just the file).
2. Run the command **without** `--final`. It makes a short half-size preview and a sheet of 8 frames in `vfx-output/`.
3. Open the sheet with Read and check it against the "Check" list below. Fix and repeat until it is right. Show the user the preview.
4. Run the same command with `--final`. Report the output path, size and any `note:` lines the tool printed.

Read [the toolkit guide](../vfx-toolkit/SKILL.md) for options shared by all commands (size, frame rate, quality, codec, framing) and for installation. Run `CMD --help` for every option. Never replace a refused effect with something else and call it by the original name: tell the user what the tool said and what footage would make it work.

## Options

- `--style shape` (needs `--shape file` or `text:WORD`), `iris`, `wipe`, `ink`, `tiles`, `particles` (the first shot breaks into its own pixels), `whip`, `zoom`, `matte` (with `--matte clip`).
- `--at` centre time in A, `--start-b` where B begins, `--duration`, `--center x,y`, `--angle`, `--softness`, `--edge "#hex"` for a lit edge.

## Check

The transition starts and ends on clean frames, the shape is readable, and the important part of each shot is not covered at the wrong moment.

## Limits

The mask is graphic: it does not follow an object in the shot. For a passing person or pillar as the wipe, supply a `--matte` clip. Both clips continue to play, so A needs footage up to the end of the transition.
