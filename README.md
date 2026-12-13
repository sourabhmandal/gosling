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

Drop your raw footage into `01_raw/a_roll/` (plus optional `01_raw/b_roll/`, `01_raw/screen/`, `01_raw/music/`, and `01_raw/_support/script.md`).

- **Agent-driven (recommended):** Ask `agy` *"Edit the video in `01_raw/a_roll/`"*. It activates the **`director`** skill and drives every stage automatically, pausing only for grouped questions and doubt review batches.
- **Manual / stage-by-stage:** Follow the workflow below.

---

## Step-by-Step Workflow

### Step 0 — Project Init & Brief
Scaffold folders/config, check macOS dependencies, and answer the brief questions once (saved to `project.json`):
```bash
uv run python scripts/init_project.py
uv run python scripts/doctor.py --json
uv run python scripts/preflight.py project_init --json
```
Record your answers (e.g., talking-head, YouTube 16:9, English, `guided` or `batch` autonomy):
```bash
uv run python scripts/config_set.py --answer video_type 0 --answer platform 0 --answer language 0 --answer autonomy 0
```
*(Add `--global` to save `platform`, `language`, or `autonomy` as defaults in `~/.config/agentic-edit/preferences.json`.)*

### Step 1 — Ingest (`01_raw/` → `02_proxies/` + `03_analysis/manifest.json`)
Probes all footage, assigns stable content-hashed clip IDs, detects VFR/mixed FPS/rotation, and builds 720p CFR VideoToolbox proxies while leaving `01_raw/` untouched:
```bash
uv run python scripts/ingest.py
uv run python scripts/preflight.py ingest --json
```
If VFR clips or mixed frame rates are detected, record your answers with `config_set.py` and re-run `ingest.py`.

### Step 2 — Transcribe (`→ 04_transcripts/<clip>.words.json`)
Answer the speaker/diarization question first (for a solo speaker, choose `0` so diarization is skipped):
```bash
uv run python scripts/preflight.py transcribe --json
uv run python scripts/config_set.py --answer diarize_needed 0
uv run python scripts/transcribe.py
```
- Uses `mlx-whisper` by default on Apple Silicon (`--backend faster-whisper` or `--model large-v3-turbo` to override).
- If 2+ people share one mic (`diarize: true` or `"probe"`), set `export HF_TOKEN=...`, install `uv sync --extra diarize`, then run `scripts/diarize.py` and `scripts/merge_speakers.py`.

### Step 3 — Analyze (`→ 03_analysis/<clip>.{scenes,silence,sheet_NN,notes}.json`)
Run scene detection, silence detection, and contact sheet generation (audio is analyzed only, never modified):
```bash
uv run python scripts/preflight.py analyze --json
uv run python scripts/scenes.py
uv run python scripts/silence.py
uv run python scripts/contact_sheet.py
# Cinematic projects with music: uv run python scripts/beats.py
```
**Agent step (`analyze` skill):** Ask `agy` to *"run the Analyst pass on the contact sheets"*. It inspects `03_analysis/<clip>.sheet_*.jpg` one clip at a time, writes `03_analysis/<clip>.notes.json`, and validates:
```bash
uv run python scripts/validate_notes.py
```

### Step 4 — Captions (`→ 04_transcripts/<clip>.clean.json` + `<clip>.srt`)
Set your glossary (names, brands, jargon) and caption style (`srt_only`, `burned_overlay`, or `both`):
```bash
uv run python scripts/preflight.py captions --json
uv run python scripts/captions_export.py --init-from-raw
```
**Agent step (`captions` skill):** Ask `agy` to *"clean up the captions using the glossary"*. It reviews chunks via `scripts/transcript_view.py`, polishes spelling/line grouping without ever changing word count or timestamps, and exports SRT:
```bash
uv run python scripts/captions_export.py
```

### Step 5 — B-Roll Index (Optional)
If you have B-roll in `01_raw/b_roll/`, enable and build the index; otherwise skip it:
```bash
uv run python scripts/preflight.py broll_index --json
uv run python scripts/config_set.py --answer broll_enabled 1   # 0 = index B-roll, 1 = skip
uv run python scripts/broll_index.py
```

### Step 6 — Edit Plan (`→ 05_edl/edl.json` + `05_edl/edl.resolved.json`)
Answer profile-specific questions (`remove_fillers`, `custom_hook`, etc.) and run retake/script helpers:
```bash
uv run python scripts/preflight.py edit_plan --json
uv run python scripts/find_retakes.py --queue-doubts
# If you have 01_raw/_support/script.md: uv run python scripts/script_align.py
```
**Agent step (`edit-plan` skill):** Ask `agy` to *"plan the rough cut EDL"*. Using the active profile in `prompts/profiles/<video_type>.json` and chunked `transcript_view.py`, it writes `05_edl/edl.json` strictly in clip IDs and word indexes (logging doubts to `03_analysis/review/queue.json`), then snaps cuts to the frame grid:
```bash
uv run python scripts/validate_edl.py --fix
```

### Step 7 — Review Queue (Doubts)
Generate frame thumbnails and resolve doubts in batches (shortcuts: `"accept all recommended"`, `"only high"`, `"defer <id>"`):
```bash
uv run python scripts/review_frames.py
uv run python scripts/review.py present
# Resolve one item:     uv run python scripts/review.py resolve r001 a
# Or accept defaults:   uv run python scripts/review.py resolve --accept-recommended
uv run python scripts/review.py apply
```
*(Zero pending high-severity items are required before `timeline-build`.)*

### Step 8 — Graphics Plan & Render (Optional — HyperFrames CLI)
Only needed if you want lower thirds, title/chapter cards, callouts, or burned captions:
```bash
cd scripts/templates/hyperframes && npm install && cd ../../..
uv run python scripts/doctor.py --test-hyperframes
```
**Agent step (`graphics-plan` skill):** Ask `agy` to *"plan the graphics"* → writes `05_edl/graphics.json`, then validate and render (cached by param hash, parallelized):
```bash
uv run python scripts/validate_graphics.py --fix
uv run python scripts/render_graphics.py
```

### Step 9 — Timeline Build & DaVinci Resolve Free Handoff (`→ 06_timeline/`)
Builds `main.otio`, `main.fcpxml`, `markers.edl`, `subtitles.srt` (linked directly to originals in `01_raw/`, audio untouched), and your project-specific `06_timeline/IMPORT.md`:
```bash
uv run python scripts/relink_media.py
uv run python scripts/build_otio.py
uv run python scripts/resolve_handoff.py
```
Open `06_timeline/IMPORT.md` and follow it in DaVinci Resolve Free:
1. Set **File → Project Settings → Master Settings** (resolution & frame rate) **first**.
2. Choose **File → Import → Timeline…** and select `06_timeline/main.otio` (or `main.fcpxml`).
3. Drag `06_timeline/subtitles.srt` onto the timeline for subtitles, and optionally import `06_timeline/markers.edl`.

### Step 10 — Revise or Fork a 9:16 Short (Optional)
- **Revisions (`revise` skill):** Tell `agy` what to change after watching in Resolve (e.g., *"tighten the intro"*, *"cut the second story"*). It edits only the affected stage, backs up the old EDL to `05_edl/history/`, shows `scripts/edl_diff.py`, and re-runs only stale downstream stages.
- **Resolve round-trip:** Export your edited timeline from Resolve into `06_timeline/roundtrip/` and run `uv run python scripts/timeline_sync.py` so manual cuts are locked.
- **Fork into a vertical 9:16 short** (reuses proxies, transcripts, and analysis):
  ```bash
  uv run python scripts/init_project.py --fork ../gosling-short --aspect 9:16
  ```

---

## Workspace Layout

- `.agents/skills/` — 14 `agy` skills (`director`, `project-init`, `doctor`, `ingest`, `transcribe`, `analyze`, `captions`, `broll-index`, `edit-plan`, `review`, `graphics-plan`, `graphics-render`, `timeline-build`, `revise`)
- `prompts/` — `questions.json`, video-type profiles (`talking_head.json`, `tutorial.json`, `cinematic.json`), and role prompts (`analyze.md`, `captions.md`, `edit_plan.md`, `graphics_plan.md`, `review.md`)
- `scripts/` — CLI scripts (`--only`, `--force`, `--dry-run`, `--json`), `lib/` shared modules, `schemas/` JSON Schemas, and `templates/hyperframes/` HTML templates
- `project.json` — single JSON configuration + stage status graph; global defaults live in `~/.config/agentic-edit/preferences.json`
