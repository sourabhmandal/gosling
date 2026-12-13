"""Shared library for the agentic-edit pipeline scripts.

Every script in scripts/ does:

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from lib import cli, config, io_atomic, ...

Modules
-------
config      project.json / global preferences loading, dotted-path get/set, folder layout
io_atomic   atomic JSON writes, backups
schemas     pydantic models for every file format (source of scripts/schemas/*.json)
timecode    seconds <-> frames <-> SMPTE, fps parsing, frame-grid snapping
hashing     stable clip ids, file / config / output hashes
review      append doubts to the central review queue
log         per-stage log files in 03_analysis/_logs/
stage       stage status records, stale detection, dependency graph
questions   question bank, ask rule, condition evaluator
cli         shared argparse flags (--only --force --dry-run --json --root) and result emitting
media       ffprobe / ffmpeg helpers
"""
