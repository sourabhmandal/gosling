"""Atomic file writes (temp file + rename) and timestamped backups."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any


def read_json(path: str | Path, default: Any = None) -> Any:
    p = Path(path)
    if not p.exists():
        return default
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_text(path: str | Path, text: str) -> Path:
    """Write text atomically: never leaves a half-written file after a crash."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{p.name}.", suffix=".tmp", dir=p.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return p


def write_json(path: str | Path, data: Any, indent: int = 2) -> Path:
    return write_text(path, json.dumps(data, indent=indent, ensure_ascii=False, default=_default) + "\n")


def _default(o: Any) -> Any:
    if isinstance(o, Path):
        return str(o)
    if hasattr(o, "model_dump"):
        return o.model_dump(mode="json", exclude_none=True)
    raise TypeError(f"not JSON serializable: {type(o).__name__}")


def timestamp() -> str:
    return time.strftime("%Y%m%d-%H%M%S")


def backup(path: str | Path, history_dir: str | Path) -> Path | None:
    """Copy `path` to history_dir/<stem>.<ts><suffix>. Returns the backup path (None if no file)."""
    p = Path(path)
    if not p.exists():
        return None
    h = Path(history_dir)
    h.mkdir(parents=True, exist_ok=True)
    dst = h / f"{p.stem}.{timestamp()}{p.suffix}"
    n = 1
    while dst.exists():
        dst = h / f"{p.stem}.{timestamp()}-{n}{p.suffix}"
        n += 1
    shutil.copy2(p, dst)
    return dst


def latest_backup(path: str | Path, history_dir: str | Path) -> Path | None:
    p = Path(path)
    h = Path(history_dir)
    if not h.exists():
        return None
    cands = sorted(h.glob(f"{p.stem}.*{p.suffix}"), key=lambda x: x.stat().st_mtime)
    return cands[-1] if cands else None
