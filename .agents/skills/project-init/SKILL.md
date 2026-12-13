---
name: project-init
description: >-
  Initialize a new Gosling video editing project or fork an existing one (e.g., into a 9:16 vertical
  short). Use this skill when setting up a workspace, creating project.json and folder scaffolds,
  collecting the video brief, or forking a project.
---

# S0. Project Init

Scaffold the project directory tree, seed `project.json` from `~/.config/agentic-edit/preferences.json`, verify macOS dependencies via `doctor`, and collect the video brief.

## Tools
- `uv run python scripts/init_project.py [--name NAME] [--aspect 16:9|9:16|1:1] --json`
- Fork existing project reusing transcripts & analysis:
  `uv run python scripts/init_project.py --fork <dest_dir> --aspect 9:16 --json`
- `uv run python scripts/doctor.py --json`
- `uv run python scripts/preflight.py project_init --json`
- `uv run python scripts/config_set.py --answer <qid> <choice> [--global] --json`

## Procedure
1. Run `init_project.py --json` to create `01_raw/{a_roll,b_roll,screen,music,_support}`, `02_proxies/`, `03_analysis/`, `04_transcripts/`, `05_edl/history/`, `06_timeline/roundtrip/`, `07_exports/{graphics,final}`, `project.json`, `AGENTS.md`, and `.gitignore`.
2. Run `doctor.py --json`. If any required tool (`ffmpeg`, `ffprobe`, `uv`, `node`) is missing, display the exact `install_cmd` (`brew install ...`) and stop — NEVER install silently.
3. Run `preflight.py project_init --json` and ask all returned unanswered brief questions in ONE grouped prompt:
   - Video type (`talking_head`, `tutorial`, or `cinematic` → selects the profile in `prompts/profiles/`)
   - Publishing platform & target length (`platform`, `target_minutes`)
   - Audience & one-sentence goal (`brief.goal`, `brief.audience`)
   - Script / outline / reference video (`has_script`, `01_raw/_support/`)
   - Spoken language(s) (`language`)
   - Autonomy mode (`guided`, `batch`, or `express`)
4. Save answers with `config_set.py --answer <qid> <choice>`. Offer once to save global-scope answers (`platform`, `language`, `autonomy`) to `~/.config/agentic-edit/preferences.json` via `--global`.
5. Report raw media count found in `01_raw/` and hand off to **`ingest`** (or **`director`**).
