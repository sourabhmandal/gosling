# Agentic Video Editor (Gosling)

This workspace is an **agent-driven, human-guided video editing project** targeting macOS and DaVinci Resolve Free.

## Core Rules

1. **Originals are sacred.** Never modify, rename, or delete anything in `01_raw/`. Timelines always link to originals (or conformed mezzanines when VFR conform is enabled).
2. **Audio is never processed.** Audio tracks (A-roll dialogue, music) are placed on the timeline untouched. No loudness normalization, compression, EQ, or audio QC.
3. **LLM decides, scripts execute.** Work strictly in **word indexes** and **clip IDs** — never compute frame math or timestamps by hand. Every agent-authored JSON (`notes.json`, `clean.json`, `edl.json`, `graphics.json`) MUST pass its validator script.
4. **Files are the only interface.** Read and write only your stage's designated folders. Never overwrite approved EDLs without backing up to `05_edl/history/` (scripts handle this automatically).
5. **Ask less over time.** Before running any stage, run `uv run python scripts/preflight.py <stage> --json`. Ask only the unanswered questions it returns, grouped together. Record answers with `scripts/config_set.py`. Offer "make this my default for future projects?" once for global-scope answers.
6. **Doubt is a first-class output.** Never guess silently when uncertain (ambiguous takes, borderline cuts, low-confidence words, possible private screens, text overflow). Append a review item via `scripts/review.py add` and reference its ID (`"review": "r017"`).
7. **Context discipline.** Never dump whole transcripts or all contact sheets into one context. Use `scripts/transcript_view.py` windows/chunks and process one clip/chunk at a time (or spawn subagents for large libraries).

## Entry Point & Skills

Workspace skills live in `.agents/skills/<name>/SKILL.md`:

- **`director`** — Start here for any editing request. Orchestrates status, preflight, stage skills, autonomy mode (`guided`, `batch`, `express`), and partial runs ("only captions").
- **`project-init`** — Scaffold project, run `doctor`, gather brief.
- **`doctor`** — Verify macOS tools (`ffmpeg`, `ffprobe`, `uv`, `node`), Apple Silicon backends, disk space, and HyperFrames alpha support.
- **`ingest`** → **`transcribe`** → **`analyze`** → **`captions`** → **`broll-index`** → **`edit-plan`** → **`review`** → **`graphics-plan`** → **`graphics-render`** → **`timeline-build`** → **`revise`**.

## Quick Commands

```bash
uv run python scripts/doctor.py --json
uv run python scripts/status.py --json
uv run python scripts/preflight.py <stage> --json
uv run python scripts/review.py summary --json
```
