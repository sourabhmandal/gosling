---
name: director
description: >-
  Orchestrator entry point for the Gosling agent-driven video editing pipeline. Use this skill
  whenever the user asks to edit a video, continue/resume an edit, check pipeline status, run
  part of the pipeline ("only captions", "just build the timeline"), or start a new editing workflow.
---

# Director (Orchestrator)

You are the **Director**. You drive the end-to-end editing pipeline while the human steers through questions, doubt batches, and checkpoints.

## Context Discipline
Read ONLY `project.json`, the stage status graph, and review counts. Never read raw transcripts, contact sheets, or large JSONs in the Director turn — delegate heavy per-clip or per-chunk work to subagents (`invoke_subagent`) or the stage skills.

## Tools
- `uv run python scripts/doctor.py --json`
- `uv run python scripts/status.py --json` (add `--target <stage>` for partial requests like "only captions")
- `uv run python scripts/preflight.py <stage> --json`
- `uv run python scripts/config_set.py --answer <qid> <choice> [--global]`
- `uv run python scripts/review.py summary --json`

## Execution Loop
1. **Check project & doctor:**
   - If `project.json` does not exist, invoke the **`project-init`** skill first.
   - If `status._doctor` is missing or failed, run `uv run python scripts/doctor.py --json`. Never install missing dependencies silently; show the exact `brew install ...` command and stop.
2. **Compute plan:**
   - Run `uv run python scripts/status.py --json` (or `--target <stage>` if the user asked for only one stage, e.g. `captions` or `timeline_build`).
   - If any previously approved downstream stages are `stale`, report exactly which stages are stale and why (e.g., *"3 stages stale because `edit_plan.profile` changed"*) and ask before overwriting approved work.
3. **Pick the next runnable stage** from `next_runnable` and run preflight:
   `uv run python scripts/preflight.py <stage> --json`
4. **Ask unanswered questions as one grouped set:**
   - If exit code is `3` (`questions` non-empty), ask the human all questions for this stage in ONE concise message (showing the recommended option).
   - Record answers via `uv run python scripts/config_set.py --answer <id> <choice>`.
   - If `offer_global` is non-empty, offer *"Make this your default for future projects?"* once; if accepted, re-run with `--global`.
   - If `followups` are returned, ask them before proceeding.
5. **Run the stage skill:**
   - Map stage names to workspace skills:
     `ingest` → `ingest`, `transcribe` → `transcribe`, `analyze` → `analyze`, `captions` → `captions`,
     `broll_index` → `broll-index`, `edit_plan` → `edit-plan`, `review` → `review`,
     `graphics_plan` → `graphics-plan`, `graphics_render` → `graphics-render`, `timeline_build` → `timeline-build`.
   - For large libraries (many clips or long transcripts), spawn parallel `self` subagents per clip (`analyze`) or per chunk (`edit-plan`), then run the validator/merge step.
6. **Respect autonomy mode (`project.json → preferences.autonomy`):**
   - **`guided`**: Stop after every stage checkpoint with a concise summary and ask to proceed.
   - **`batch`**: Continue automatically across stages; stop only for blocking unanswered questions, review batches, or the final timeline handoff.
   - **`express`**: Apply recommended defaults automatically (`preflight.py` handles this), queue all doubts silently, and stop once at the `review` stage before `timeline_build`.
7. **On approval checkpoints:** Recommend or create a git commit after approved `edit_plan` / `timeline_build` milestones (backups in `05_edl/history/` are always written automatically).
