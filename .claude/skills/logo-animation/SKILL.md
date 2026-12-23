---
name: logo-animation
description: Animate a logo reveal: light sweep, line drawing, assembling fragments or 3D extrusion, over a colour, footage or transparent. Use for logo stings, intros, end cards and logo animation.
argument-hint: "<logo> [style] [background] [tagline]"
---

# logo-animation

`CMD` below stands for `python3 "${CLAUDE_SKILL_DIR}/../vfx-toolkit/vfx.py"`.

```bash
CMD logo --logo logo.png --style sweep --background "#0b0b0f" --tagline "חוויה אחרת"
CMD logo --logo logo.svg --style extrude --background venue.mp4 --bg-dim 0.5
CMD logo --logo logo.png --style draw --accent "#ff5a2c"        # transparent ProRes 4444
```

## Workflow

1. Work out the inputs from the request: `$ARGUMENTS`. Ask only for what cannot be inferred (usually just the file).
2. Run the command **without** `--final`. It makes a short half-size preview and a sheet of 8 frames in `vfx-output/`.
3. Open the sheet with Read and check it against the "Check" list below. Fix and repeat until it is right. Show the user the preview.
4. Run the same command with `--final`. Report the output path, size and any `note:` lines the tool printed.

Read [the toolkit guide](../vfx-toolkit/SKILL.md) for options shared by all commands (size, frame rate, quality, codec, framing) and for installation. Run `CMD --help` for every option. Never replace a refused effect with something else and call it by the original name: tell the user what the tool said and what footage would make it work.

## Options

- `--style sweep` (Remotion, light passes over the logo), `draw` (outline draws, then fills), `assemble` (pieces fly in), `extrude` (Three.js, real thickness).
- `--background transparent` (default) writes a `.mov` with alpha for any editor. A colour or a file writes `.mp4`.
- `--duration`, `--hold`, `--width`, `--accent`, `--tagline`, `--tagline-color`, `--font-file`, `--sound none`.

## Check

The finished logo matches the original artwork and colours exactly, stays readable for at least a second, and sits inside the safe area.

## Limits

Needs a transparent PNG/WebP, an SVG, or a logo on a flat background. It refuses a logo on a photo. `draw` suits simple artwork; gradients and photos do not have outlines.
