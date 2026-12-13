"""Stage status records, the dependency graph and stale detection.

Every stage, on success, calls:

    stage.finish(root, "transcribe", outputs=[...paths...])

which writes project.json -> status.transcribe =
    {ok, at, run_id, config_hash, inputs_hash, outputs, outputs_hash, upstream: {stage: run_id}}

A stage is *stale* when its config block changed, an upstream stage re-ran (different run_id),
an upstream stage is itself stale, or (ingest only) the 01_raw tree changed.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Iterable

from . import config as C
from . import hashing

# config paths whose change invalidates a stage (relative to project.json)
CONFIG_KEYS: dict[str, list[str]] = {
    "ingest": ["stages.ingest", "output.fps", "role_overrides"],
    "transcribe": ["stages.transcribe", "brief.language"],
    "analyze": ["stages.analyze", "brief.video_type"],
    "captions": ["stages.captions", "preferences.glossary"],
    "broll_index": ["stages.broll_index"],
    "edit_plan": ["stages.edit_plan", "brief", "output.fps"],
    "review": [],
    "graphics_plan": ["stages.graphics.templates", "preferences.style", "people"],
    "graphics_render": ["stages.graphics", "output.fps", "output.resolution", "preferences.style"],
    "timeline_build": ["stages.timeline", "output"],
}


def pipeline(cfg: dict) -> dict[str, dict]:
    return cfg.get("pipeline") or C.template_project()["pipeline"]


def topo(cfg: dict) -> list[str]:
    pl = pipeline(cfg)
    order: list[str] = []
    seen: set[str] = set()

    def visit(s: str, stack: tuple = ()) -> None:
        if s in seen:
            return
        if s in stack:
            raise ValueError(f"pipeline cycle: {' -> '.join(stack + (s,))}")
        for u in pl.get(s, {}).get("needs", []) + pl.get(s, {}).get("optional", []):
            if u in pl:
                visit(u, stack + (s,))
        seen.add(s)
        order.append(s)

    for s in pl:
        visit(s)
    return order


def upstream_of(cfg: dict, s: str) -> list[str]:
    n = pipeline(cfg).get(s, {})
    return list(n.get("needs", [])) + list(n.get("optional", []))


def downstream_of(cfg: dict, s: str) -> list[str]:
    """All stages that (transitively) depend on s, in topo order."""
    out: list[str] = []
    for t in topo(cfg):
        if t != s and any(u == s or u in out for u in upstream_of(cfg, t)):
            out.append(t)
    return out


def config_hash(cfg: dict, s: str) -> str:
    return hashing.json_hash({k: C.get(cfg, k) for k in CONFIG_KEYS.get(s, [f"stages.{s}"])})


def raw_hash(root: Path, cfg: dict) -> str:
    ign = C.get(cfg, "stages.ingest.ignore", [".DS_Store", "._*"])
    return hashing.tree_listing_hash(C.Paths(root).raw, ignore=[*ign, "_support"])


def finish(root: Path, s: str, outputs: Iterable[str | Path] = (), *, inputs_hash: str | None = None,
           skipped: bool = False, extra: dict[str, Any] | None = None) -> dict:
    """Record a successful stage run. Reloads project.json so concurrent answers are not lost."""
    cfg = C.load_project(root)
    outs = sorted({str(Path(o).resolve().relative_to(root.resolve())) if Path(o).is_absolute() else str(o)
                   for o in outputs})
    out_hash = hashing.files_hash([root / o for o in outs], root) if outs else hashing.json_hash(time.time())
    status = cfg.setdefault("status", {})
    rec = {
        "ok": True,
        "skipped": skipped,
        "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "config_hash": config_hash(cfg, s),
        "inputs_hash": inputs_hash if inputs_hash is not None else (raw_hash(root, cfg) if s == "ingest" else None),
        "outputs": outs,
        "outputs_hash": out_hash,
        "run_id": hashing.json_hash([out_hash, s, skipped]),
        "upstream": {u: status[u].get("run_id") for u in upstream_of(cfg, s) if u in status and status[u].get("ok")},
    }
    if extra:
        rec.update(extra)
    status[s] = rec
    C.save_project(root, cfg)
    return rec


def fail(root: Path, s: str, error: str, extra: dict | None = None) -> None:
    cfg = C.load_project(root)
    prev = cfg.setdefault("status", {}).get(s, {})
    prev.update({"ok": False, "error": error, "failed_at": time.strftime("%Y-%m-%dT%H:%M:%S")})
    if extra:
        prev.update(extra)
    cfg["status"][s] = prev
    C.save_project(root, cfg)


def states(root: Path, cfg: dict | None = None) -> dict[str, dict]:
    """stage -> {state: ok|stale|never_run|failed|skipped, reasons: [...], at}"""
    cfg = cfg or C.load_project(root)
    st = cfg.get("status", {})
    pl = pipeline(cfg)
    out: dict[str, dict] = {}
    for s in topo(cfg):
        rec = st.get(s)
        reasons: list[str] = []
        if not rec or "ok" not in rec:
            out[s] = {"state": "never_run", "reasons": []}
            continue
        if not rec.get("ok"):
            out[s] = {"state": "failed", "reasons": [rec.get("error", "failed")], "at": rec.get("failed_at")}
            continue
        if rec.get("config_hash") != config_hash(cfg, s):
            reasons.append(f"config changed ({', '.join(CONFIG_KEYS.get(s, [f'stages.{s}']))})")
        if s == "ingest" and rec.get("inputs_hash") and rec["inputs_hash"] != raw_hash(root, cfg):
            reasons.append("01_raw changed (new, removed or modified footage)")
        rec_up = rec.get("upstream", {})
        for u in pl[s].get("needs", []):
            us = out.get(u, {}).get("state")
            if us in ("never_run", "failed"):
                reasons.append(f"required stage '{u}' is {us}")
            elif us == "stale":
                reasons.append(f"upstream '{u}' is stale")
            elif rec_up.get(u) != st.get(u, {}).get("run_id"):
                reasons.append(f"upstream '{u}' re-ran")
        for u in pl[s].get("optional", []):
            us = out.get(u, {}).get("state")
            if us in ("ok", "skipped") and rec_up.get(u) != st.get(u, {}).get("run_id"):
                reasons.append(f"optional upstream '{u}' changed")
            elif us == "stale":
                reasons.append(f"optional upstream '{u}' is stale")
        state = "stale" if reasons else ("skipped" if rec.get("skipped") else "ok")
        out[s] = {"state": state, "reasons": reasons, "at": rec.get("at")}
    return out


def runnable(root: Path, cfg: dict | None = None) -> list[str]:
    """Stages that need (re)running and whose required upstream stages are all done."""
    cfg = cfg or C.load_project(root)
    ss = states(root, cfg)
    pl = pipeline(cfg)
    done = {"ok", "skipped"}
    return [s for s in topo(cfg)
            if ss[s]["state"] not in done and all(ss.get(u, {}).get("state") in done for u in pl[s].get("needs", []))]


def chain_to(cfg: dict, target: str) -> list[str]:
    """Minimal dependency chain (required stages only) to reach `target`, in run order."""
    pl = pipeline(cfg)
    need: list[str] = []

    def visit(s: str) -> None:
        for u in pl.get(s, {}).get("needs", []):
            visit(u)
        if s not in need:
            need.append(s)

    visit(target)
    return need


def require(root: Path, s: str, cfg: dict | None = None) -> list[str]:
    """Return a list of problems if required upstream stages are not done (empty list = ok to run)."""
    cfg = cfg or C.load_project(root)
    ss = states(root, cfg)
    probs = []
    for u in pipeline(cfg).get(s, {}).get("needs", []):
        if ss.get(u, {}).get("state") not in ("ok", "skipped"):
            probs.append(f"'{s}' needs '{u}' but it is {ss.get(u, {}).get('state', 'unknown')}")
    return probs
