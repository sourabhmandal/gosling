"""project.json + global preferences: discovery, loading, dotted-path access, folder layout."""
from __future__ import annotations

import copy
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import io_atomic

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = SCRIPTS_DIR.parent
TEMPLATES_DIR = SCRIPTS_DIR / "templates"
PROMPTS_DIR_DEFAULT = REPO_DIR / "prompts"

GLOBAL_PREFS = Path(os.environ.get("AGENTIC_EDIT_PREFS",
                                   Path.home() / ".config" / "agentic-edit" / "preferences.json"))

_MISSING = object()


# --------------------------------------------------------------------------- layout
@dataclass(frozen=True)
class Paths:
    root: Path

    @property
    def project(self) -> Path: return self.root / "project.json"
    @property
    def raw(self) -> Path: return self.root / "01_raw"
    @property
    def support(self) -> Path: return self.raw / "_support"
    @property
    def proxies(self) -> Path: return self.root / "02_proxies"
    @property
    def mezzanine(self) -> Path: return self.proxies / "mezzanine"
    @property
    def analysis(self) -> Path: return self.root / "03_analysis"
    @property
    def manifest(self) -> Path: return self.analysis / "manifest.json"
    @property
    def review_dir(self) -> Path: return self.analysis / "review"
    @property
    def queue(self) -> Path: return self.review_dir / "queue.json"
    @property
    def logs(self) -> Path: return self.analysis / "_logs"
    @property
    def transcripts(self) -> Path: return self.root / "04_transcripts"
    @property
    def edl_dir(self) -> Path: return self.root / "05_edl"
    @property
    def edl(self) -> Path: return self.edl_dir / "edl.json"
    @property
    def edl_resolved(self) -> Path: return self.edl_dir / "edl.resolved.json"
    @property
    def graphics(self) -> Path: return self.edl_dir / "graphics.json"
    @property
    def graphics_resolved(self) -> Path: return self.edl_dir / "graphics.resolved.json"
    @property
    def history(self) -> Path: return self.edl_dir / "history"
    @property
    def timeline(self) -> Path: return self.root / "06_timeline"
    @property
    def roundtrip(self) -> Path: return self.timeline / "roundtrip"
    @property
    def exports(self) -> Path: return self.root / "07_exports"
    @property
    def graphics_out(self) -> Path: return self.exports / "graphics"
    @property
    def final(self) -> Path: return self.exports / "final"
    @property
    def prompts(self) -> Path:
        p = self.root / "prompts"
        return p if p.exists() else PROMPTS_DIR_DEFAULT
    @property
    def templates_hf(self) -> Path:
        p = self.root / "scripts" / "templates" / "hyperframes"
        return p if p.exists() else TEMPLATES_DIR / "hyperframes"

    # per-clip files
    def words(self, clip: str) -> Path: return self.transcripts / f"{clip}.words.json"
    def clean(self, clip: str) -> Path: return self.transcripts / f"{clip}.clean.json"
    def srt(self, clip: str) -> Path: return self.transcripts / f"{clip}.srt"
    def speakers(self, clip: str) -> Path: return self.transcripts / f"{clip}.speakers.json"
    def scenes(self, clip: str) -> Path: return self.analysis / f"{clip}.scenes.json"
    def silence(self, clip: str) -> Path: return self.analysis / f"{clip}.silence.json"
    def notes(self, clip: str) -> Path: return self.analysis / f"{clip}.notes.json"
    def beats(self, clip: str) -> Path: return self.analysis / f"{clip}.beats.json"
    def proxy(self, clip: str) -> Path: return self.proxies / f"{clip}.mp4"
    def sheets(self, clip: str) -> list[Path]:
        return sorted(self.analysis.glob(f"{clip}.sheet_*.jpg"))

    def all_dirs(self) -> list[Path]:
        return [self.raw / "a_roll", self.raw / "b_roll", self.raw / "screen", self.raw / "music",
                self.support, self.proxies, self.analysis, self.review_dir, self.logs,
                self.transcripts, self.edl_dir, self.history, self.timeline, self.roundtrip,
                self.graphics_out, self.final]


def find_root(start: str | Path | None = None) -> Path:
    """Project root = nearest ancestor containing project.json (or $AGENTIC_EDIT_ROOT, or cwd)."""
    env = os.environ.get("AGENTIC_EDIT_ROOT")
    if start is None and env:
        return Path(env).expanduser().resolve()
    p = Path(start or os.getcwd()).expanduser().resolve()
    for cand in [p, *p.parents]:
        if (cand / "project.json").exists():
            return cand
    return p


# --------------------------------------------------------------------------- dotted paths
def get(d: dict, path: str, default: Any = None) -> Any:
    cur: Any = d
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return default
    return cur


def has(d: dict, path: str) -> bool:
    return get(d, path, _MISSING) is not _MISSING


def set_(d: dict, path: str, value: Any) -> None:
    parts = path.split(".")
    cur = d
    for part in parts[:-1]:
        if not isinstance(cur.get(part), dict):
            cur[part] = {}
        cur = cur[part]
    cur[parts[-1]] = value


def unset(d: dict, path: str) -> None:
    parts = path.split(".")
    cur = d
    for part in parts[:-1]:
        cur = cur.get(part)
        if not isinstance(cur, dict):
            return
    cur.pop(parts[-1], None)


def is_unanswered(value: Any) -> bool:
    """A config value counts as unanswered if it is null/missing or the literal "ask"."""
    return value is None or value == "ask"


def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def flatten(d: dict, prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in d.items():
        key = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict) and v:
            out.update(flatten(v, key))
        else:
            out[key] = v
    return out


# --------------------------------------------------------------------------- project / prefs
def template_project() -> dict:
    return io_atomic.read_json(TEMPLATES_DIR / "project.json")


def load_project(root: Path) -> dict:
    p = Paths(root).project
    if not p.exists():
        raise FileNotFoundError(f"no project.json in {root}. Run: uv run python scripts/init_project.py")
    data = io_atomic.read_json(p)
    # fill keys added to the template after this project was created (never overrides answers)
    return deep_merge(template_project(), data)


def save_project(root: Path, cfg: dict) -> None:
    io_atomic.write_json(Paths(root).project, cfg)


def load_global() -> dict:
    return io_atomic.read_json(GLOBAL_PREFS, default={}) or {}


def save_global(prefs: dict) -> None:
    io_atomic.write_json(GLOBAL_PREFS, prefs)


def set_global(path: str, value: Any) -> None:
    g = load_global()
    set_(g, path, value)
    save_global(g)


def stage_cfg(cfg: dict, stage: str) -> dict:
    """Config block for a pipeline stage (graphics_plan/graphics_render share stages.graphics)."""
    key = {"graphics_plan": "graphics", "graphics_render": "graphics",
           "timeline_build": "timeline"}.get(stage, stage)
    return cfg.get("stages", {}).get(key, {}) or {}
