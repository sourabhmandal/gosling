---
name: analyze
description: >-
  Run scene detection, silence detection, contact sheet generation, optional music beat analysis,
  and Analyst visual shot inspection to produce 03_analysis/<clip>.notes.json. Use for visual and
  structural analysis of video footage before edit planning.
---

# S3. Analyze (Analyst Agent)

Detect scenes, silences, optional music beats, build contact sheets, and inspect one clip at a time to produce `03_analysis/<clip>.notes.json`. Audio is analyzed only — never modified.

## Tools
- `uv run python scripts/preflight.py analyze --json`
- `uv run python scripts/scenes.py [--only CLIP] --json`
- `uv run python scripts/silence.py [--only CLIP] --json`
- `uv run python scripts/contact_sheet.py [--only CLIP] --json`
- `uv run python scripts/beats.py [--only CLIP] --json` (cinematic projects with music clips)
- `uv run python scripts/validate_notes.py [--only CLIP] --json`
- Prompt guide: [prompts/analyze.md](../../../prompts/analyze.md)

## Procedure
1. **Preflight:** Run `uv run python scripts/preflight.py analyze --json` (asks once for `stages.analyze.avoid` — logos, people, private/NSFW screens to avoid — and saves globally/per-project).
2. **Mechanical analysis:** Run in order:
   - `uv run python scripts/scenes.py --json` (queues borderline scene cuts within `borderline_band`)
   - `uv run python scripts/silence.py --json` (queues long silences that may be deliberate pauses)
   - `uv run python scripts/contact_sheet.py --json`
   - If `brief.video_type == "cinematic"` and music clips exist: `uv run python scripts/beats.py --json`
3. **Visual Analyst pass (context discipline):**
   - Read [prompts/analyze.md](../../../prompts/analyze.md).
   - Inspect contact sheets **one clip at a time** (use `read_file` on `03_analysis/<clip>.sheet_01.jpg`, etc.). For multi-clip libraries, spawn one `self` subagent per clip so contexts stay small.
   - Write `03_analysis/<clip>.notes.json` matching `scripts/schemas/notes.schema.json`.
   - In `tutorial` mode, record `screen_state` on every scene (`"terminal open"`, `"loading screen"`, etc.).
   - Flag `on_screen_text: true` where text/UI exists and `sensitive: true` for private/avoid-listed content.
4. **Validate:** Run `uv run python scripts/validate_notes.py --json`. Automatically queues doubts for `confidence < 0.5` and `sensitive` / avoid-list hits, and marks `analyze` complete.
