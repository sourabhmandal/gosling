Inputs: analysis/transcript_view.txt (words are `index:word`), analysis/scenes.json (if present).
Output: edl/edl.json matching scripts/edl.schema.json. Never write timestamps or frames.

## Rules:

- Reference only word indices from transcript_view.txt. Cut at phrase boundaries, never mid-word.
- Retakes: when a line appears multiple times, keep the best take (clean delivery, no stumbles,
  best energy). Put the reason in `note`.
- Remove filler (um, uh, "you know") and false starts by splitting cuts around them.
- Hook: choose the strongest 5-15s claim and make it cuts[0] with role "hook".
- Add `chapter` titles at topic changes.
- B-roll: only where the speaker mentions something visual or a jump cut needs covering.
  Every entry needs a `reason`. Max 8s each. Only use clips from raw/ listed in analysis/broll_index.json.
- Do not invent words or ranges. If unsure, keep more rather than less.
- Never modify or delete anything in 01_raw/ directory
- All output go to numbered folders; never over-write, version files (i.e. v001, v002, etc)
- Target: 1080p/30, audio -14 LUFS (Youtube) unless told otherwise.
- Every cut decision must be written in 04_edl_xmls/cutlog.md; use simple plain text format with timecode and reason.
- Export timelines as as FCPXML or EDL with source timecodes intact.
- Ask before running anything longer than 10 minutes.

## Edit decision task

Workflow:
1. Write edl/edl.json.
2. Run: python scripts/resolve_edl.py 30   (use the project fps)
3. If it prints errors, fix edl.json and rerun until it prints OK. Never edit the validator.
4. Stop and summarize: total duration, chapters, hook choice, cuts removed. Wait for my approval.