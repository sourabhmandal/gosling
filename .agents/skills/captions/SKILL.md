---
name: captions
description: >-
  Clean raw word transcripts using the glossary, fix casing and caption line grouping without ever
  altering word count or timestamps, and export SRT files. Use when cleaning transcripts or when
  the user asks for captions/subtitles only.
---

# S4. Captions (Captions Editor Agent)

Produce validated `04_transcripts/<clip>.clean.json` and `04_transcripts/<clip>.srt` from immutable `<clip>.words.json`.

## Tools
- `uv run python scripts/preflight.py captions --json`
- `uv run python scripts/transcript_view.py [--list-chunks] [<clip> --chunk N] --json`
- `uv run python scripts/captions_export.py [--init-from-raw] [--only CLIP] --json`
- Prompt guide: [prompts/captions.md](../../../prompts/captions.md)

## Rules
- You MAY edit word spelling (`w`), casing, punctuation, and caption `groups`.
- You MAY NEVER change word count, `i`, `s`, or `e` timestamps. `captions_export.py` rejects violations.

## Procedure
1. **Preflight:** Run `uv run python scripts/preflight.py captions --json` (asks for `preferences.glossary` names/brands/jargon and `stages.captions.style`: `srt_only`, `burned_overlay`, or `both`).
2. **Seed clean transcripts:** Run `uv run python scripts/captions_export.py --init-from-raw --json` to generate initial `<clip>.clean.json` with glossary replacements and auto line grouping.
3. **Windowed cleanup:** Read [prompts/captions.md](../../../prompts/captions.md). Inspect each clip chunk-by-chunk via `scripts/transcript_view.py <clip> --chunk N`. Fix clear ASR errors, punctuation, and awkward caption line breaks in `04_transcripts/<clip>.clean.json`.
4. **Doubts:** Any proper noun heard once with low confidence and absent from `glossary` is queued to `03_analysis/review/queue.json` so the human confirms spelling (which then grows `preferences.glossary`).
5. **Validate & export:** Run `uv run python scripts/captions_export.py --json`. Fix every reported error until exit code 0.
