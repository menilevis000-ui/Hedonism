---
name: beat-sync
description: Cut clips to the beat of a music track, with beat detection and optional transitions. Use for beat synchronization, music edits, cutting on the beat.
argument-hint: "<clips...> <music> [duration]"
---

# beat-sync

`CMD` below stands for `python3 "${CLAUDE_SKILL_DIR}/../vfx-toolkit/vfx.py"`.

```bash
CMD beat-sync --input a.mp4 b.mp4 c.mp4 --music track.mp3 --duration 15 --every 4,2,2,1,1
CMD beats track.mp3
```

## Workflow

1. Work out the inputs from the request: `$ARGUMENTS`. Ask only for what cannot be inferred (usually just the file).
2. Run the command **without** `--final`. It makes a short half-size preview and a sheet of 8 frames in `vfx-output/`.
3. Open the sheet with Read and check it against the "Check" list below. Fix and repeat until it is right. Show the user the preview.
4. Run the same command with `--final`. Report the output path, size and any `note:` lines the tool printed.

Read [the toolkit guide](../vfx-toolkit/SKILL.md) for options shared by all commands (size, frame rate, quality, codec, framing) and for installation. Run `CMD --help` for every option. Never replace a refused effect with something else and call it by the original name: tell the user what the tool said and what footage would make it work.

## Options

- Selects the strongest moments and changes shot on the beat. `--every` is beats per shot, or a repeating pattern. `--order given` keeps the file order.
- `--bpm` sets the tempo by hand. Detection can land on half or double tempo; then pass the right `--bpm` or halve/double `--every`.
- `--transition cut|flash|whip|zoom|...`, `--punch`, `--music-start`, `--clip-db`.
- The preview writes a numbered `*_plan_v01.json`. Edit shots or lengths there and render with `--plan file.json`.

## Check

Listen to the preview or compare `beats` with the plan: cuts fall on beats, no shot repeats unintentionally, and shots with action are long enough to read.

## Limits

Works on music with a clear pulse. It refuses tracks without one unless `--bpm` is given. A steady tempo is assumed after the last detected beat. Music rights are the user's responsibility.
