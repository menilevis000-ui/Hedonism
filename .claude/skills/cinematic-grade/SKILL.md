---
name: cinematic-grade
description: Cinematic colour grading with built-in looks or your own LUT, balance, highlight glow, grain, vignette and bars. Use for colour grading, film look, matching event footage.
argument-hint: "<video> [look]"
---

# cinematic-grade

`CMD` below stands for `python3 "${CLAUDE_SKILL_DIR}/../vfx-toolkit/vfx.py"`.

```bash
CMD grade --input clip.mp4 --look gala-gold --compare
CMD grade --input drone_dlog.mp4 --input-lut DLogM_to_Rec709.cube --look teal-orange
```

## Workflow

1. Work out the inputs from the request: `$ARGUMENTS`. Ask only for what cannot be inferred (usually just the file).
2. Run the command **without** `--final`. It makes a short half-size preview and a sheet of 8 frames in `vfx-output/`.
3. Open the sheet with Read and check it against the "Check" list below. Fix and repeat until it is right. Show the user the preview.
4. Run the same command with `--final`. Report the output path, size and any `note:` lines the tool printed.

Read [the toolkit guide](../vfx-toolkit/SKILL.md) for options shared by all commands (size, frame rate, quality, codec, framing) and for installation. Run `CMD --help` for every option. Never replace a refused effect with something else and call it by the original name: tell the user what the tool said and what footage would make it work.

## Options

- `--look clean|teal-orange|gala-gold|concert|corporate-cool|film|noir`, `--strength`, or `--lut file.cube`.
- `--exposure` (stops), `--temperature`, `--no-balance`, `--glow`, `--grain`, `--vignette`, `--bars`.
- `--compare` puts the original on the left; remove it for the final.
- The final render also saves the look as a `.cube` for other editors.

## Check

Skin looks natural, white logos stay white, screens and brand colours are still recognisable, and shadows keep detail.

## Limits

Log footage needs the camera maker's conversion LUT (`--input-lut`); the tool notes footage that looks like log but cannot identify the profile. Clipped highlights cannot be recovered.
