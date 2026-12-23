---
name: auto-reel
description: Build a finished vertical reel from raw clips: select moments, cut to music, grade, add titles, logo end card and sound. Use for automatic reel editing, event recap, Instagram Reel.
argument-hint: "<clips...> [music] [title] [logo] [duration]"
---

# auto-reel

`CMD` below stands for `python3 "${CLAUDE_SKILL_DIR}/../vfx-toolkit/vfx.py"`.

```bash
CMD auto-reel --input footage/*.mp4 --music track.mp3 --duration 20 --mode corporate --look clean \
  --title "Summit\n2026" --caption "6-9=Main stage" --logo logo.png --tagline "See you next year" --accent "#ff5a2c"
CMD auto-reel --plan vfx-output/a_auto-reel_plan_v01.json --logo logo.png --final
```

## Workflow

1. Work out the inputs from the request: `$ARGUMENTS`. Ask only for what cannot be inferred (usually just the file).
2. Run the command **without** `--final`. It makes a short half-size preview and a sheet of 8 frames in `vfx-output/`.
3. Open the sheet with Read and check it against the "Check" list below. Fix and repeat until it is right. Show the user the preview.
4. Run the same command with `--final`. Report the output path, size and any `note:` lines the tool printed.

Read [the toolkit guide](../vfx-toolkit/SKILL.md) for options shared by all commands (size, frame rate, quality, codec, framing) and for installation. Run `CMD --help` for every option. Never replace a refused effect with something else and call it by the original name: tell the user what the tool said and what footage would make it work.

## Options

- The preview writes a numbered `*_plan_v01.json` with every shot, time, speed, transition and text. Review the sheet, replace weak shots or fix text in the plan, then render with `--plan`. Repeat the other options (`--look`, `--logo`, `--tagline`) with the plan.
- Selection and rhythm: `--mode`, `--every`, `--order`, `--bpm`, `--transition`, `--punch`. Graphics: `--title`, `--caption "START-END=TEXT"`, `--logo-style`, `--accent`, `--end-color`, `--font-file`. Sound: `--clip-db`, `--no-fx`, `--lufs`.
- To include speed ramps, tracked text or bullet time, render those shots first with their own commands and pass the results as inputs with `--order given`.

## Check

First shot is strong, no moment repeats, titles are correct and inside the safe area, nothing important is cropped in 9:16 (`--focus`, `--fit blur`), and the logo colours are exact.

## Limits

Moments are chosen by measurable quality, not by meaning, so review them. About one distinct moment is needed per shot; the tool notes when footage is too short. Without `--music` cuts follow a fixed tempo and clip sound is kept.
