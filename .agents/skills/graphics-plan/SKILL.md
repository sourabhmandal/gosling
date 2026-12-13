---
name: graphics-plan
description: >-
  Plan motion graphics (lower thirds, title cards, chapter cards, callouts, burned captions) into
  05_edl/graphics.json using HyperFrames template schemas and validate against the EDL and Analyst
  notes. Use when planning graphics overlays for the timeline.
---

# S8. Graphics Plan (Motion Designer Agent)

Read the approved EDL and HyperFrames template manifests and produce validated `05_edl/graphics.json` + `05_edl/graphics.resolved.json`.

## Tools
- `uv run python scripts/preflight.py graphics_plan --json`
- `uv run python scripts/list_templates.py --json`
- `uv run python scripts/validate_graphics.py --fix --json`
- Prompt guide: [prompts/graphics_plan.md](../../../prompts/graphics_plan.md)

## Procedure
1. **Preflight:** Run `uv run python scripts/preflight.py graphics_plan --json`.
   - Asks for speaker lower-third names/titles (saved once to `project.json → people`), chapter cards preference, and brand style (`preferences.style`) if unset.
2. **Inspect templates:** Run `uv run python scripts/list_templates.py --json` to read exact parameter names, required fields, and `max_chars` constraints for `lower_third`, `title_card`, `chapter_card`, `caption_style_a`, and `callout`.
3. **Author `05_edl/graphics.json`:** Follow [prompts/graphics_plan.md](../../../prompts/graphics_plan.md). Anchor every item with `{"clip": "<id>", "word": <index>}` inside a kept EDL cut.
4. **Validate:** Run `uv run python scripts/validate_graphics.py --fix --json`.
   - Automatically checks required params, anchor bounds, text overflow (`max_chars`), inconsistent name spellings across items, and overlap with Analyst `on_screen_text` — queuing doubts where needed.
   - Fix all errors until exit code 0.
