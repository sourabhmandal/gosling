"""Per-stage log files: 03_analysis/_logs/<stage>-<timestamp>.log (plus stderr)."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

from .config import Paths
from .io_atomic import timestamp

_loggers: dict[str, logging.Logger] = {}


def get(stage: str, root: Path | None = None, quiet: bool = False) -> logging.Logger:
    """Logger that writes to the stage log file. Console output goes to stderr so stdout stays JSON-clean."""
    if stage in _loggers:
        return _loggers[stage]
    lg = logging.getLogger(f"agentic-edit.{stage}")
    lg.setLevel(logging.DEBUG)
    lg.propagate = False
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S")
    if root is not None:
        logs = Paths(root).logs
        try:
            logs.mkdir(parents=True, exist_ok=True)
            fh = logging.FileHandler(logs / f"{stage}-{timestamp()}.log", encoding="utf-8")
            fh.setFormatter(fmt)
            fh.setLevel(logging.DEBUG)
            lg.addHandler(fh)
        except OSError:
            pass
    sh = logging.StreamHandler(sys.stderr)
    sh.setFormatter(logging.Formatter(f"[{stage}] %(message)s"))
    sh.setLevel(logging.WARNING if quiet else logging.INFO)
    lg.addHandler(sh)
    _loggers[stage] = lg
    return lg
