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

- **Agentic workflow (recommended):** Open `agy` inside this repo folder and talk to it in plain English — it automatically loads `AGENTS.md` and the 14 workspace skills in `.agents/skills/*/SKILL.md`.
- **Manual / CLI workflow:** Run the Python scripts directly (see [Manual / CLI Step-by-Step Workflow](#manual--cli-step-by-step-workflow) below).

---

## Agentic Workflow Guide (Using `agy`)

### How `agy` Accesses the Pipeline
When you start `agy` from the `gosling` directory, `agy` automatically discovers:
- **`AGENTS.md`** — global project rules (never touch `01_raw/`, never process audio, always validate JSON, queue doubts instead of guessing).
- **`.agents/skills/<name>/SKILL.md`** — all 14 stage skills. You don't need to memorize scripts; `agy` reads each skill's description and loads the right skill based on your request (or you can name a skill explicitly, e.g. *"use the `edit-plan` skill"*).

### Step-by-Step Conversation with `agy`

#### 1. Start the edit (`director` → `project-init` → `doctor`)
Open `agy` in this folder and prompt:
> *"Edit the video in `01_raw/a_roll/`."*

What `agy` does:
- Activates the **`director`** skill, runs `doctor.py` and `status.py`, and calls `preflight.py project_init`.
- Asks your unanswered brief questions in **one grouped message** (video type: talking-head/tutorial/cinematic, platform & target length, audience/goal, script?, language, autonomy mode).

What you reply:
> *"Talking-head for YouTube, ~8 minutes, English, no script, guided mode. Make YouTube + English my defaults for future projects."*

`agy` saves answers to `project.json` (and global defaults to `~/.config/agentic-edit/preferences.json`) so it never asks them again.

#### 2. Ingest & Transcribe (`ingest` → `transcribe`)
`agy` scans `01_raw/`, builds 720p VideoToolbox proxies, and checks `preflight.py transcribe`:
- If footage has VFR or mixed FPS, `agy` asks once before conforming.
- Asks how many speakers & mic setup (e.g. *"Just one person"* → skips diarization; *"2+ on shared mic"* → enables conditional pyannote or 3-min probe).
- Runs `mlx-whisper` (Apple Silicon) and queues any low-confidence stretches to `03_analysis/review/queue.json`.

#### 3. Visual Analysis & Captions (`analyze` → `captions` → `broll-index`)
- **`analyze` (Analyst):** Runs scene/silence detection and contact sheets, asks once if there is anything to avoid (private screens/logos), then visually inspects `03_analysis/<clip>.sheet_*.jpg` one clip at a time (or spawns parallel subagents on multi-clip projects) to write `03_analysis/<clip>.notes.json`.
- **`captions` (Captions editor):** Asks for your glossary (brand/person spellings) and caption style (`SRT only`, `burned`, or `both`), cleans transcripts chunk-by-chunk, and exports validated `.srt` files.
- **`broll-index` (optional):** Asks if you have B-roll to index; skips cleanly if not.

#### 4. Rough Cut Planning (`edit-plan`)
`agy` activates the **Editor** role using the matching profile (`talking_head.json`, `tutorial.json`, or `cinematic.json`):
- Asks only profile-relevant questions (e.g., remove filler words? pull a stronger hook?).
- Runs retake detection (and script alignment if `01_raw/_support/script.md` exists), edits in chunks via `transcript_view.py`, writes `05_edl/edl.json` strictly in clip IDs & word indexes, and runs `validate_edl.py --fix`.
- Stops with a checkpoint summary: cut count, total duration vs target, hook choice, chapters, and doubt count.

#### 5. Resolve Doubts in Batches (`review`)
`agy` activates the **Reviewer** role, generates thumbnails (`03_analysis/review/<id>.jpg`), and presents up to 8 doubts at a time sorted by severity (`high` → `medium` → `low`), each with snippet, timecode, thumbnail path, and recommended option.

What you can reply:
- *"Accept all recommended"*
- *"r001 b, r002 a, defer r004"*
- *"Show me only high-severity items"*

`agy` applies every decision to `edl.json`/glossary and re-validates.

#### 6. Optional Motion Graphics (`graphics-plan` → `graphics-render`)
Say *"Add lower thirds and chapter cards"* (or *"Skip graphics"*):
- **`graphics-plan` (Motion designer):** Asks once for speaker names/titles (saved to `project.json → people`), plans `05_edl/graphics.json`, and checks for text overflow or overlap with on-screen text.
- **`graphics-render`:** Renders overlays in parallel via the HyperFrames CLI into `07_exports/graphics/`.

#### 7. Build & Import to DaVinci Resolve (`timeline-build`)
Once zero high-severity review items remain, `agy` checks media paths, builds `06_timeline/main.otio`, `main.fcpxml`, `markers.edl`, `subtitles.srt`, and writes `06_timeline/IMPORT.md`. Follow `IMPORT.md` to import into DaVinci Resolve Free (all originals linked, audio untouched).

#### 8. Revise or Repurpose (`revise` / `project-init --fork`)
After watching the rough cut in Resolve, just tell `agy` what to change:
- *"The intro is too slow — tighten the first 30 seconds and cut the second story."* → activates **`revise`**, backs up the old EDL to `05_edl/history/`, shows the diff, and re-runs only stale downstream stages.
- *"I made manual trims in Resolve and exported to `06_timeline/roundtrip/` — sync them and keep my edits locked."* → runs `timeline_sync.py`.
- *"Turn this into a 60-second 9:16 vertical short."* → forks the project reusing proxies, transcripts, and analysis, and re-runs `edit-plan` only.

### Autonomy Modes (Control How Often `agy` Stops)
| Mode | How it feels | When to use |
|---|---|---|
| `guided` | Stops at every stage checkpoint and asks all unanswered questions | Your first project |
| `batch` | Runs stages continuously; stops only for blocking questions & review batches | Everyday editing |
| `express` | Uses recommended defaults, queues all doubts, stops once at the end for a single review | Fast rough cuts |

Switch anytime by telling `agy`: *"Switch autonomy mode to `batch`."*

### Handy `agy` Prompts
- *"Check project status"* → runs `status.py` and shows stale/next stages & open doubts
- *"Run doctor and test HyperFrames alpha"* → runs `doctor` skill (`--test-hyperframes`)
- *"Only generate captions and SRT for this video"* → `director` runs minimal chain (`ingest` → `transcribe` → `captions`)
- *"Resume where we left off"* → idempotent resume after a crash or closed laptop
- *"I added two new B-roll clips to `01_raw/b_roll/`"* → ingests only new files and marks downstream stages stale

---

## Manual / CLI Step-by-Step Workflow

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
- Uses `mlx-whisper` by default on Apple Silicon (`--backend faster-whisper` or `--model distill-large-v3` to override).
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
