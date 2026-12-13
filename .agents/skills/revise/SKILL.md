---
name: revise
description: >-
  Apply human feedback after watching a rough cut in DaVinci Resolve ("cut the second story",
  "intro is too slow", "fix lower third spelling", "try a different profile") or sync manual edits
  exported back from Resolve in 06_timeline/roundtrip/. Use for any post-rough-cut revision loop.
---

# S11. Revise (Feedback & Round-Trip Loop)

Translate free-text human feedback into the smallest affected stage change, preserve backups in `05_edl/history/`, show a clean diff, and re-run only downstream stages marked stale.

## Tools
- `uv run python scripts/status.py --json`
- `uv run python scripts/edl_diff.py [--old PATH] [--new PATH] --json`
- `uv run python scripts/validate_edl.py --fix --json`
- `uv run python scripts/validate_graphics.py --fix --json`
- Optional Resolve round-trip sync: `uv run python scripts/timeline_sync.py [TIMELINE_PATH] --json`

## Procedure
1. **Map feedback to the smallest stage:**
   - Caption/spelling fix → `04_transcripts/<clip>.clean.json` + `preferences.glossary` → re-run `captions_export.py` (and `timeline_build` for SRT).
   - Graphic text/timing/name tweak → `05_edl/graphics.json` → `validate_graphics.py --fix` → `render_graphics.py` (param-hash cache re-renders ONLY changed items!) → `timeline_build`.
   - Cut/pacing/hook/story change → `05_edl/edl.json` → `validate_edl.py --fix` → show `edl_diff.py` → re-run stale downstream stages (`graphics_*` if anchors shifted, then `timeline_build`).
   - Full rough-cut restart (new profile or target length) → update `project.json` via `config_set.py`, keep old EDL safely in `05_edl/history/`, re-run `edit-plan`.
   - Manual Resolve edits preserved → user exports `.otio`/`.fcpxml` into `06_timeline/roundtrip/`, run `scripts/timeline_sync.py --json` (marks manual cuts `"locked": true` so future AI passes never overwrite them).
2. **Always validate and diff:** After editing `05_edl/edl.json`, run `validate_edl.py --fix` (auto-backs up previous EDL) followed by `edl_diff.py` and show the diff summary to the human.
3. **Re-run only stale downstream stages:** Check `scripts/status.py --json` and re-run only stages marked `stale`. Never overwrite approved work silently.
