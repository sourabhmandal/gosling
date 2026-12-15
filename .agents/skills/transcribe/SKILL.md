---
name: transcribe
description: >-
  Transcribe speech clips to word-level timestamps using mlx-whisper (Apple Silicon), whisper.cpp,
  or faster-whisper, with conditional speaker diarization (pyannote) or per-clip speaker mapping.
  Use when generating transcripts in 04_transcripts/<clip>.words.json.
---

# S2. Transcribe (Conditional Diarization)

Generate raw immutable word-level transcripts `04_transcripts/<clip>.words.json` (`[{i,w,s,e,conf,spk?}]`).

## Tools
- `uv run python scripts/preflight.py transcribe --json`
- `uv run python scripts/transcribe.py [--only CLIP] [--backend auto|mlx-whisper|faster-whisper|whisper.cpp] [--model MODEL] --json`
- `uv run python scripts/diarize.py [--probe] [--only CLIP] --json` (only if `stages.transcribe.diarize` is `true` or `"probe"`)
- `uv run python scripts/merge_speakers.py [--only CLIP] --json`

## Procedure
1. **Preflight first:** Run `uv run python scripts/preflight.py transcribe --json`.
   - Asks how many speakers & mic setup (`diarize_needed`):
     - 1 speaker → `diarize: false`
     - 2+ shared mic → `diarize: true` + follow-up `num_speakers` + check `$HF_TOKEN` env var (never saved to JSON)
     - 2+ separate mics/cameras → `diarize: false`, `speaker_from: "clip"` + `clip_speakers` map
     - Not sure → `diarize: "probe"` (tests first 3 minutes)
   - Ask all returned questions together, record with `scripts/config_set.py`.
2. **Transcribe:** Run `uv run python scripts/transcribe.py --json`.
   - Default on Apple Silicon is `mlx-whisper`; Intel falls back to `faster-whisper`.
   - Clips with no detectable speech are marked `speech: false` (treated as B-roll/cinematic downstream).
   - Grouped low-confidence stretches and long non-speech stretches (>15s) are appended to `03_analysis/review/queue.json`.
3. **Conditional speaker labels:**
   - If `diarize == "probe"`: run `uv run python scripts/diarize.py --probe --json`, report distinct speaker count to human, confirm `true`/`false`, then proceed.
   - If `diarize == true`: run `uv run python scripts/diarize.py --json`, then `uv run python scripts/merge_speakers.py --json`.
   - If `speaker_from == "clip"`: run `uv run python scripts/merge_speakers.py --json`.
4. **Failure handling:** On model download failure, `transcribe.py` retries once and suggests a smaller model (`--model large-v3-turbo`, `--model distil-large-v3`, or `medium` / `small`).
