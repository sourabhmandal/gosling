"""Convenience loaders for pipeline data files (manifest, transcripts, analysis)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from . import config as C
from . import io_atomic


def manifest(root: Path) -> dict:
    return io_atomic.read_json(C.Paths(root).manifest, default={"clips": [], "facts": {}})


def clips(root: Path, *, roles: set[str] | None = None, ok_only: bool = True) -> dict[str, dict]:
    """clip id -> manifest entry (ordered as in the manifest)."""
    out = {}
    for c in manifest(root).get("clips", []):
        if ok_only and c.get("status") != "ok":
            continue
        if roles and c.get("role") not in roles:
            continue
        out[c["id"]] = c
    return out


def words(root: Path, clip: str, prefer_clean: bool = True) -> list[dict]:
    """Word list for a clip. Clean text if available (timestamps are identical by contract)."""
    P = C.Paths(root)
    if prefer_clean and P.clean(clip).exists():
        return io_atomic.read_json(P.clean(clip))["words"]
    data = io_atomic.read_json(P.words(clip))
    if data is None:
        raise FileNotFoundError(f"no transcript for {clip}: {P.words(clip)}")
    return data["words"]


def words_file(root: Path, clip: str) -> dict[str, Any] | None:
    return io_atomic.read_json(C.Paths(root).words(clip))


def media_path(root: Path, clip: dict, cfg: dict | None = None, for_timeline: bool = True) -> Path:
    """Path a stage should read: originals for the timeline (or mezzanine if conformed), proxy for analysis."""
    if for_timeline:
        if clip.get("mezzanine") and Path(root / clip["mezzanine"]).exists() and \
                not C.get(cfg or {}, "stages.timeline.use_originals_even_if_vfr", False):
            return root / clip["mezzanine"]
        return Path(clip["path"])
    if clip.get("proxy") and (root / clip["proxy"]).exists():
        return root / clip["proxy"]
    return Path(clip["path"])


def active_profile(root: Path, cfg: dict) -> dict:
    """prompts/profiles/<video_type>.json deep-merged with stages.edit_plan.overrides."""
    name = C.get(cfg, "stages.edit_plan.profile") or C.get(cfg, "brief.video_type") or "talking_head"
    prof = io_atomic.read_json(C.Paths(root).prompts / "profiles" / f"{name}.json", default={}) or {}
    return C.deep_merge(prof, C.get(cfg, "stages.edit_plan.overrides", {}) or {})
