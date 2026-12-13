---
name: doctor
description: >-
  Diagnose macOS environment readiness for Gosling video editing: checks ffmpeg/ffprobe, uv, node,
  Apple Silicon vs Intel backends, Whisper model cache, disk space vs proxy size, conditional
  HF_TOKEN, and runs a 1-frame HyperFrames CLI alpha export test. Use when troubleshooting setup
  or verifying HyperFrames alpha support.
---

# Doctor (macOS Environment & HyperFrames Verification)

## Tools
- Standard check: `uv run python scripts/doctor.py --json`
- Full check including 1-frame HyperFrames alpha render test:
  `uv run python scripts/doctor.py --test-hyperframes --json`

## What It Checks
1. **macOS binaries:** `ffmpeg`, `ffprobe`, `uv`, `node`, `npx`. If missing, prints exact `brew install ...` — never installs silently.
2. **Hardware & backends:** Apple Silicon (`arm64`) → recommends `h264_videotoolbox` proxies and `mlx-whisper`; Intel → CPU `libx264` and `faster-whisper`.
3. **Python packages & optional extras:** `mlx-whisper`, `faster-whisper`, `opentimelineio`, `scenedetect`, `pillow`, plus optional `pyannote.audio` (`--extra diarize`), `librosa` (`--extra beats`), `sentence-transformers` (`--extra broll`), `mcp` (`--extra mcp`).
4. **Disk space:** Compares free GB against estimated 720p proxy size for `01_raw/`.
5. **`HF_TOKEN` env var:** Checked ONLY if `stages.transcribe.diarize` is `true` or `"probe"`. Never stored in JSON.
6. **HyperFrames CLI & alpha test:** Runs a 1-frame `hyperframes render --format mov` test, probes `pix_fmt` for alpha, and saves `stages.graphics.alpha_mode` (`"alpha"` or `"chroma_key"`) to `project.json`. Notes macOS Gatekeeper prompt risk on first Node/HyperFrames run.

## Failure Handling
Report every missing dependency with the exact manual command for the user to run (`brew install ...`, `uv sync`, or `cd scripts/templates/hyperframes && npm install`).
