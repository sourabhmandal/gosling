"""Hashes: stable clip ids, quick content hashes, config/output hashes."""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Iterable

_CHUNK = 1 << 20  # 1 MiB


def quick_hash(path: str | Path, n: int = 12) -> str:
    """Content hash of size + first/middle/last MiB. Fast on multi-GB camera files, stable across renames."""
    p = Path(path)
    size = p.stat().st_size
    h = hashlib.sha1(str(size).encode())
    with p.open("rb") as f:
        for off in (0, max(0, size // 2 - _CHUNK // 2), max(0, size - _CHUNK)):
            f.seek(off)
            h.update(f.read(_CHUNK))
    return h.hexdigest()[:n]


def slug(text: str, max_len: int = 24) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-zA-Z0-9]+", "-", t).strip("-").lower()
    return (t[:max_len].rstrip("-")) or "clip"


def clip_id(path: str | Path) -> str:
    """Stable clip id = filename slug + short content hash, e.g. 'interview-cam-a-3fa2c1'."""
    p = Path(path)
    return f"{slug(p.stem)}-{quick_hash(p, 6)}"


def json_hash(obj: Any, n: int = 16) -> str:
    return hashlib.sha1(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:n]


def file_sig(path: Path) -> str:
    """Cheap signature for an output file: JSON/text by content, big media by size+mtime."""
    if not path.exists():
        return "missing"
    if path.suffix in {".json", ".srt", ".md", ".txt", ".otio", ".fcpxml", ".edl"} and path.stat().st_size < 50 << 20:
        return hashlib.sha1(path.read_bytes()).hexdigest()[:16]
    st = path.stat()
    return f"{st.st_size}-{int(st.st_mtime)}"


def files_hash(paths: Iterable[str | Path], root: Path | None = None) -> str:
    items = []
    for p in sorted(Path(x) for x in paths):
        rel = str(p.relative_to(root)) if root and p.is_absolute() and p.is_relative_to(root) else str(p)
        items.append((rel, file_sig(p if p.is_absolute() or root is None else root / p)))
    return json_hash(items)


def tree_listing_hash(folder: Path, ignore: Iterable[str] = ()) -> str:
    """Hash of (relative path, size, mtime) for every file under folder. Detects added/changed footage."""
    import fnmatch
    ign = list(ignore)
    items = []
    if folder.exists():
        for p in sorted(folder.rglob("*")):
            if p.is_file() and not any(fnmatch.fnmatch(p.name, g) for g in ign):
                st = p.stat()
                items.append((str(p.relative_to(folder)), st.st_size, int(st.st_mtime)))
    return json_hash(items)
