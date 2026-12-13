---
name: broll-index
description: >-
  Build or query the optional B-roll semantic search index (CLIP embeddings with notes/keyword
  fallback) over 01_raw/b_roll clips. Use when matching B-roll footage against script or transcript topics.
---

# S5. B-Roll Index (Optional)

Index B-roll scenes into `03_analysis/broll_index.json` (+ `broll_index.npy` when CLIP is installed) so `edit-plan` can search footage by meaning.

## Tools
- `uv run python scripts/preflight.py broll_index --json`
- Build index: `uv run python scripts/broll_index.py [--force] --json`
- Search index: `uv run python scripts/broll_index.py --query "description" --top 5 --json`

## Procedure
1. **Preflight:** Run `uv run python scripts/preflight.py broll_index --json` (asks *"Do you have B-roll to match against what is said?"*).
2. If the user says no (`stages.broll_index.enabled: false`), run `uv run python scripts/broll_index.py --json` — it marks the stage `skipped` so `edit-plan` will never place B-roll slots pointing to missing footage.
3. If enabled, run `uv run python scripts/broll_index.py --json`. Uses CLIP (`clip-ViT-B-32`) if `sentence-transformers` is installed (`uv sync --extra broll`), or falls back cleanly to keyword/notes matching over `<clip>.notes.json`.
4. During `edit-plan`, query with `--query "..."`. Any match scoring below `review.min_broll_score` (default `0.25`) is marked `below_threshold: true` and should be queued as a doubt if used.
