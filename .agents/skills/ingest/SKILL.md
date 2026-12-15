---
name: ingest
description: >-
  Ingest raw footage from 01_raw/**, assign stable content-hashed clip IDs, probe fps/VFR/rotation/
  timecode, infer clip roles, build 720p CFR VideoToolbox proxies, and optionally conform VFR clips.
  Use when adding or scanning footage for a video editing project.
---

# S1. Ingest

Scan `01_raw/**` (read-only), build `03_analysis/manifest.json` and 720p CFR proxies in `02_proxies/`.

## Tools
- `uv run python scripts/ingest.py [--only CLIP] [--force] [--dry-run] --json`
- `uv run python scripts/preflight.py ingest --json`
- `uv run python scripts/config_set.py --answer <qid> <choice> --json`

## Procedure
1. Run `uv run python scripts/ingest.py --json`.
   - Ignores `.DS_Store`, `._*`, and `01_raw/_support/`.
   - Assigns stable clip IDs (`<slug>-<6char-hash>`) so renames never break references.
   - Builds 720p CFR proxies with `h264_videotoolbox` on Mac under `caffeinate -i`.
   - Logs corrupt/zero-duration files as `status: "error"` and queues doubts without aborting the batch.
   - Flags duplicate content hashes and audio-less A-roll clips into `03_analysis/review/queue.json`.
2. After initial scan writes manifest `facts`, run `uv run python scripts/preflight.py ingest --json`:
   - **Mixed FPS** → asks which timeline FPS to use (`output.fps`).
   - **VFR clips** (phones/screen recordings) → asks whether to create CFR ProRes copies in `02_proxies/mezzanine/` (`stages.ingest.conform_vfr`).
   - **Uncertain roles** → asks human to classify (`role_overrides`).
   - **Multi-cam candidates** → asks if matching-time/duration clips are two angles of the same shoot (`stages.ingest.multicam_groups`).
3. If `output.fps_policy` was set to `majority_aroll`, `conform_vfr = true`, or roles/multicam were updated during preflight, re-run `uv run python scripts/ingest.py --json` so `output.fps`, mezzanine conforms, and updated manifest roles are resolved before downstream stages.
4. **Failure handling:** If `01_raw/` is an unmounted external drive, pause and instruct the user to reconnect the drive and retry.
