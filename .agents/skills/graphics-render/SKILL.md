---
name: graphics-render
description: >-
  Render planned graphics from 05_edl/graphics.resolved.json via the pinned HyperFrames CLI into
  07_exports/graphics/<id>.mov (ProRes 4444 alpha or chroma-key fallback) with per-item param-hash
  caching and parallel execution. Use when rendering graphics assets before timeline build.
---

# S9. Graphics Render (HyperFrames CLI)

Render every item in `05_edl/graphics.resolved.json` using the pinned HyperFrames CLI in `scripts/templates/hyperframes/package.json`.

## Tools
- `uv run python scripts/doctor.py --test-hyperframes --json` (verify CLI flags and alpha export before first render)
- `uv run python scripts/render_graphics.py [--only ID[,ID]] [--force] [--dry-run] --json`

## Procedure
1. **Verify HyperFrames once:** If HyperFrames has not been tested in this environment, run `uv run python scripts/doctor.py --test-hyperframes --json`.
   - If `scripts/templates/hyperframes/node_modules/.bin/hyperframes` is missing, instruct the user to run `cd scripts/templates/hyperframes && npm install` (never install silently; note potential macOS Gatekeeper prompt on first run).
   - If alpha MOV export is unsupported in the installed HyperFrames version, `doctor.py` automatically switches `stages.graphics.alpha_mode` to `"chroma_key"` (`#00FF00` fallback), which `resolve_handoff.py` documents in `IMPORT.md`.
2. **Render:** Run `uv run python scripts/render_graphics.py --json`.
   - Renders items in parallel (capped by CPU cores) under `caffeinate -i`.
   - Caches by param hash — reruns only render missing or changed items.
   - Writes `07_exports/graphics/<id>.mov` and `07_exports/graphics/index.json`.
3. **Failure handling:** Each item renders independently. If any fail, report the failed IDs and retry only those via `--only g002,g005`.
