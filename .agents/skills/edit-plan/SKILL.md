---
name: edit-plan
description: >-
  Plan the rough cut EDL (05_edl/edl.json) using the active video-type profile (talking_head,
  tutorial, or cinematic), map-reduce transcript chunking, retake detection, optional script
  alignment, and strict frame-grid validation. Use when creating or re-creating an edit plan.
---

# S6. Edit Plan (Editor Agent)

Author `05_edl/edl.json` strictly in **clip IDs and word indexes** (or scene indexes for no-speech clips) and validate it into `05_edl/edl.resolved.json`.

## Tools
- `uv run python scripts/preflight.py edit_plan --json`
- `uv run python scripts/transcript_view.py --list-chunks --json` and `<clip> --chunk N`
- `uv run python scripts/find_retakes.py --queue-doubts --json`
- `uv run python scripts/script_align.py --json` (if a script exists in `01_raw/_support/`)
- `uv run python scripts/broll_index.py --query "..." --json` (if B-roll index exists)
- `uv run python scripts/review.py add ...`
- `uv run python scripts/validate_edl.py --fix --json`
- Prompt & profiles: [prompts/edit_plan.md](../../../prompts/edit_plan.md) and `prompts/profiles/<video_type>.json`

## Procedure
1. **Preflight:** Run `uv run python scripts/preflight.py edit_plan --json`. Ask profile-specific unanswered questions (e.g. `remove_fillers` / `custom_hook` for talking-head, `tutorial_dead_air` / `chapter_per_step` for tutorial, `music_track` / `shot_order` for cinematic, `target_hard_limit` if target length is set).
2. **Load active profile:** Read `prompts/profiles/<video_type>.json` (plus any `stages.edit_plan.overrides` in `project.json`) and [prompts/edit_plan.md](../../../prompts/edit_plan.md).
3. **Run helpers:**
   - For speech projects: run `find_retakes.py --queue-doubts --json` and (if `brief.has_script`) `script_align.py --json`.
   - List chunks via `transcript_view.py --list-chunks --json`.
4. **Map-reduce edit:**
   - **Map:** Read each chunk (`transcript_view.py <clip> --chunk N`). For long videos (>3 chunks), spawn parallel `self` subagents per chunk to draft kept word ranges, cut notes, and doubts.
   - **Reduce (global pass):** Assemble `05_edl/edl.json` (hook, ordered cuts, chapters, B-roll, markers, music). Respect `stages.edit_plan.selected_clips` if set and preserve any `"locked": true` cuts.
   - **Simultaneous A-roll + screen recordings:** If `screen` clips were recorded during the same shoot as `a_roll` (overlapping spoken dialogue), NEVER duplicate speech by sequencing them back-to-back. Keep the A-roll clip as the V1/A1 dialogue spine and overlay synchronized clean screen segments as V2 `broll`, strictly excluding any `sensitive: true` or `usability: "bad"` scenes from `03_analysis/<clip>.notes.json`.
   - **Doubts:** For every ambiguous take, suspected real-word filler, tight cut, or subjective hook choice, run `scripts/review.py add ...` and attach `"review": "<id>"` on the EDL entry.
5. **Validate:** Run `uv run python scripts/validate_edl.py --fix --json`. Never edit the validator; fix `05_edl/edl.json` until exit code 0. Previous EDLs are automatically backed up to `05_edl/history/`.
6. **Checkpoint:** Present a concise summary: cut count, total duration vs `brief.target_minutes`, hook choice, chapter list, and pending doubt count.
