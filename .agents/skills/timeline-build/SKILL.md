---
name: timeline-build
description: >-
  Verify pre-flight gates, relink any moved originals, build OpenTimelineIO (.otio), FCPXML
  (.fcpxml), CMX3600 markers EDL, timeline-aligned SRT subtitles, and generate DaVinci Resolve Free
  macOS IMPORT.md instructions. Use when building or exporting the timeline for Resolve handoff.
---

# S10. Timeline Build & DaVinci Resolve Free Handoff

Assemble the multi-track timeline pointing strictly at **original media** (never proxies; audio completely untouched) and generate `06_timeline/IMPORT.md`.

## Tools
- `uv run python scripts/relink_media.py [--search DIR] --json`
- `uv run python scripts/preflight.py timeline_build --json`
- `uv run python scripts/build_otio.py [--name NAME] --json`
- `uv run python scripts/resolve_handoff.py --json`

## Pre-Flight Gates (Enforced by `build_otio.py`)
1. **Zero pending high-severity review items** in `03_analysis/review/queue.json`. (Surface any deferred items before proceeding.)
2. **All planned graphics rendered** in `07_exports/graphics/index.json` (if `05_edl/graphics.json` has items).
3. **All referenced source media exist** on disk. If an external drive was moved/unplugged, run `relink_media.py --search <dir>` (matches by clip ID → filename+duration → content hash).

## Track Layout
- `V1 A-roll` — originals (or VFR-conformed mezzanine)
- `V2 B-roll` — B-roll overlays
- `V3 Graphics` — HyperFrames overlays
- `A1 Dialogue` — A-roll audio placed **as-is, zero processing**
- `A2 Music` — music tracks placed **as-is, zero processing**
- Plus `06_timeline/subtitles.srt`, `06_timeline/markers.edl`, `06_timeline/timeline_report.json`, and `06_timeline/IMPORT.md`

## Procedure
1. Check `scripts/relink_media.py --json` and `scripts/preflight.py timeline_build --json`.
2. Run `uv run python scripts/build_otio.py --json`.
3. Run `uv run python scripts/resolve_handoff.py --json` to write `06_timeline/IMPORT.md` with exact Resolve Free Project Settings (fps & resolution FIRST, before `File → Import → Timeline`), SRT steps, and any chroma-key graphics notes.
4. Present `06_timeline/IMPORT.md` summary to the user.
