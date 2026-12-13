# Gosling — Agent-Driven, Human-Guided Video Editor (macOS)

Footage in `01_raw/`, DaVinci Resolve Free timeline out in `06_timeline/`.

- **Agent drives, human steers:** `agy` proposes and executes through workspace skills (`.agents/skills/`), asking grouped clarifying questions that are saved once and never asked again.
- **Files are the only interface:** every stage reads/writes its own numbered folder (`01_raw/` → `07_exports/`). `01_raw/` is strictly read-only.
- **LLM decides, scripts execute:** the agent works in clip IDs and word indexes — never frame math. Every agent output passes a strict validator script.
- **Audio is never processed:** dialogue and music tracks are placed on the timeline untouched.
- **HyperFrames CLI graphics:** HTML/GSAP templates rendered via pinned HyperFrames CLI (`scripts/templates/hyperframes/`), with ProRes 4444 alpha or automatic chroma-key fallback.
- **Doubt is a first-class output:** uncertain takes, low-confidence words, borderline cuts, or overflowing graphics go to `03_analysis/review/queue.json` and are presented in batches.

## Prerequisites (macOS)

```bash
brew install ffmpeg uv node
uv sync
# Optional extras (only install if needed):
#   uv sync --extra diarize   # pyannote shared-mic speaker diarization
#   uv sync --extra beats     # librosa cinematic beat grid
#   uv sync --extra broll     # CLIP semantic B-roll search
#   uv sync --extra mcp       # optional FastMCP stdio wrapper
# HyperFrames CLI (for graphics-render stage):
#   cd scripts/templates/hyperframes && npm install
```

## Quick Start

Ask `agy` to edit your video (it activates the **`director`** skill), or run scripts directly:

```bash
uv run python scripts/init_project.py
uv run python scripts/doctor.py --json
uv run python scripts/status.py --json
```

## Workspace Layout

- `.agents/skills/` — 14 `agy` skills (`director`, `project-init`, `doctor`, `ingest`, `transcribe`, `analyze`, `captions`, `broll-index`, `edit-plan`, `review`, `graphics-plan`, `graphics-render`, `timeline-build`, `revise`)
- `prompts/` — `questions.json`, video-type profiles (`talking_head.json`, `tutorial.json`, `cinematic.json`), and role prompts (`analyze.md`, `captions.md`, `edit_plan.md`, `graphics_plan.md`, `review.md`)
- `scripts/` — CLI scripts (`--only`, `--force`, `--dry-run`, `--json`), `lib/` shared modules, `schemas/` JSON Schemas, and `templates/hyperframes/` HTML templates
- `project.json` — single JSON configuration + stage status graph; global defaults live in `~/.config/agentic-edit/preferences.json`
