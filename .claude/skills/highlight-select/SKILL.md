---
name: highlight-select
description: Find the strongest moments in raw footage by sharpness, exposure, motion, steadiness, colour and sound. Use for automatic highlight selection, culling and finding the best shots.
argument-hint: "<clips...> [mode] [count]"
---

# highlight-select

`CMD` below stands for `python3 "${CLAUDE_SKILL_DIR}/../vfx-toolkit/vfx.py"`.

```bash
CMD highlights --input footage/*.mp4 --mode concert --count 12 --length 1.5
```

## Workflow

1. Work out the inputs from the request: `$ARGUMENTS`. Ask only for what cannot be inferred (usually just the file).
2. Run the command **without** `--final`. It makes a short half-size preview and a sheet of 8 frames in `vfx-output/`.
3. Open the sheet with Read and check it against the "Check" list below. Fix and repeat until it is right. Show the user the preview.
4. Run the same command with `--final`. Report the output path, size and any `note:` lines the tool printed.

Read [the toolkit guide](../vfx-toolkit/SKILL.md) for options shared by all commands (size, frame rate, quality, codec, framing) and for installation. Run `CMD --help` for every option. Never replace a refused effect with something else and call it by the original name: tell the user what the tool said and what footage would make it work.

## Options

- `--mode balanced|concert|corporate|detail` changes the weights. `--count`, `--length`, `--per-clip`, `--order time`.
- Writes a ranked JSON with times and reasons, a contact sheet and a montage.
- **Then review the picks yourself:** read the sheet and judge what the scores cannot: faces, eyes closed, speaker mid-word, the right logo, repeated content. Raise `--count` and choose from the larger set. Tell the user which picks you dropped and why.

## Check

Picks are different from each other and show the event, not only the sharpest wall.

## Limits

Scores measure the picture and sound. They do not recognise people, emotions or key moments. Long footage takes time: roughly the time needed to decode it.
