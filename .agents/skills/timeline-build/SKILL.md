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

## Resolve Path & Timecode Compatibility Rules (`build_otio.py`)
- **OTIO (`.otio`) `target_url` MUST be a plain absolute POSIX path** (`str(path.resolve())`, no `file://` prefix and no `%20` percent-encoding) with `ExternalReference.name = path.name`. DaVinci Resolve's `.otio` importer fails to locate clips (`N out of N clips not yet found`) when `target_url` uses percent-encoded `file://` URIs on paths containing spaces.
- **FCPXML (`.fcpxml`) `src` MUST use RFC-3986 `file://` URIs** (`Path(url).as_uri()`). `build_otio.py` clones the timeline and converts `ExternalReference.target_url` to `file://` URIs only for the `fcpx_xml` adapter.
- **Embedded source start timecode MUST be preserved:** Cameras and NLE exports often embed a non-zero start timecode (e.g. `01:00:00:00`, probed into `03_analysis/manifest.json → timecode`). `build_otio.py` offsets both `ExternalReference.available_range` and `Clip.source_range` by each clip's embedded start timecode (and `timeline_sync.py` subtracts `available_range.start_time` on roundtrip) so Resolve never reports *"Mismatch between specified target timecodes [00:00:00:00 ...) and located file timecodes [01:00:00:00 ...)"*.
- **Per-segment V1/A1 linking (`Resolve_OTIO`):** Set `metadata["Resolve_OTIO"] = {"Resolve OTIO Meta Version": "1.0"}` on the timeline and assign a unique 1-based integer `metadata["Resolve_OTIO"]["Link Group ID"]` to each V1 video + A1 audio pair so Resolve links each segment's video and audio while keeping consecutive segments independent.
- **VFR / mixed-FPS `available_range` duration:** When a clip's native fps differs from the timeline fps, compute `available_range` duration from `duration_s` at the timeline rate rather than raw source-rate `nb_frames`.
- If a user still sees *"clips were not yet found"* in Resolve after rebuilding with plain POSIX paths, instruct them to click **Yes** on Resolve's search-folder prompt and select the project root folder (covering `01_raw/` and `07_exports/graphics/`), or add the project folder under **Preferences → Media Storage**.

## Procedure
1. Check `scripts/relink_media.py --json` and `scripts/preflight.py timeline_build --json`.
2. Run `uv run python scripts/build_otio.py --json`.
3. Run `uv run python scripts/resolve_handoff.py --json` to write `06_timeline/IMPORT.md` with exact Resolve Free Project Settings (fps & resolution FIRST, before `File → Import → Timeline`), SRT steps, media-search relink fallback, and any chroma-key graphics notes.
4. Present `06_timeline/IMPORT.md` summary to the user.
