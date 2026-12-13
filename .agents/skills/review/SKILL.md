---
name: review
description: >-
  Present batches of doubts from 03_analysis/review/queue.json with thumbnails, snippets, and
  recommended options, record human decisions, apply them to edl.json/graphics.json/glossary, and
  re-validate. Use whenever pending review items exist before graphics or timeline build.
---

# S7. Review (Reviewer Agent)

Surface doubts from `03_analysis/review/queue.json` in human-friendly batches, record answers, apply them through validators, and clear all high-severity gates.

## Tools
- `uv run python scripts/review_frames.py --json` (extracts `03_analysis/review/<id>.jpg` thumbnails)
- `uv run python scripts/review.py summary --json`
- `uv run python scripts/review.py present [--include-deferred] [--severity high] --json`
- `uv run python scripts/review.py resolve <id> <key> [--note TEXT] --json`
- `uv run python scripts/review.py resolve --accept-recommended [--stage S] [--severity high] --json`
- `uv run python scripts/review.py defer <id> [...] --json` (medium/low only; high cannot be deferred)
- `uv run python scripts/review.py apply --json`
- Prompt guide: [prompts/review.md](../../../prompts/review.md)

## Procedure
1. Run `uv run python scripts/review_frames.py --json` so every visual doubt has a JPEG thumbnail.
2. Run `uv run python scripts/review.py present --json` (shows at most `review.batch_size`, default 8, sorted `high` → `medium` → `low`).
3. Present the batch concisely following [prompts/review.md](../../../prompts/review.md). Always remind the human of the shortcuts: **"accept all recommended"**, **"only high"**, or **"defer <id>"**.
4. Record decisions with `review.py resolve ...` (or `defer`), then run `uv run python scripts/review.py apply --json`.
   - `apply` runs structured ops, updates `edl.json`/`graphics.json`/`glossary`, re-runs `validate_edl.py --fix`, and marks `review` stage complete once `pending_high == 0`.
5. Repeat until zero pending high-severity items remain. Before `timeline-build`, remind the human of any deferred items (`review.py present --include-deferred`).
