"""S5 broll-index (optional): index B-roll scenes for semantic search by edit-plan.

Uses CLIP (sentence-transformers `clip-ViT-B-32`) when installed (`uv sync --extra broll`),
writing 03_analysis/broll_index.json + 03_analysis/broll_index.npy.
Falls back cleanly to keyword/notes scoring over <clip>.notes.json if CLIP is not installed.

Examples:
    uv run python scripts/broll_index.py
    uv run python scripts/broll_index.py --query "founder pitching at whiteboard" --top 5
"""
from __future__ import annotations

import math
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, io_atomic, log, media, stage as S


def _load_clip(model_name: str):
    try:
        from sentence_transformers import SentenceTransformer
        return SentenceTransformer(model_name)
    except ImportError:
        return None


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]{2,}", text.lower())}


def _build(root: Path, cfg: dict, lg, dry_run: bool, force: bool) -> dict[str, Any]:
    P = C.Paths(root)
    bcfg = C.stage_cfg(cfg, "broll_index")
    idx_path = P.analysis / "broll_index.json"
    npy_path = P.analysis / "broll_index.npy"

    bclips = [c for c in D.clips(root).values() if c.get("role") == "b_roll" and c.get("has_video")]
    if not bclips:
        if not dry_run:
            S.finish(root, "broll_index", outputs=[], skipped=True)
        return {"summary": "no B-roll clips in manifest (stage skipped)", "skipped": True, "entries": 0}

    if idx_path.exists() and not force:
        prev = io_atomic.read_json(idx_path)
        return {"summary": f"broll index cached ({len(prev.get('entries', []))} scenes)", "cached": True}

    entries: list[dict[str, Any]] = []
    for c in bclips:
        cid = c["id"]
        scenes = (io_atomic.read_json(P.scenes(cid), default={}) or {}).get("scenes") or [
            {"index": 0, "start_s": 0.0, "end_s": c.get("duration_s", 5.0)}
        ]
        notes_by_sc = {
            n["scene"]: n for n in (io_atomic.read_json(P.notes(cid), default={}) or {}).get("scenes", [])
        }
        for sc in scenes:
            n = notes_by_sc.get(sc["index"], {})
            desc = " ".join(filter(None, [
                n.get("shot_type"), n.get("subject"), n.get("description"),
                " ".join(n.get("tags", [])), Path(c["rel_path"]).stem.replace("-", " ").replace("_", " "),
            ]))
            entries.append({
                "clip": cid,
                "rel_path": c["rel_path"],
                "scene": sc["index"],
                "start_s": sc["start_s"],
                "end_s": sc["end_s"],
                "dur_s": round(max(0.1, sc["end_s"] - sc["start_s"]), 3),
                "usability": n.get("usability", "ok"),
                "text": desc.strip(),
            })

    if dry_run:
        return {"summary": f"dry-run: would index {len(entries)} B-roll scene(s)"}

    model_name = bcfg.get("model", "clip-ViT-B-32")
    model = _load_clip(model_name)
    mode = "notes_keyword"
    outputs: list[Path] = [idx_path]

    if model is not None:
        from PIL import Image
        lg.info("encoding %d B-roll keyframes with %s", len(entries), model_name)
        imgs = []
        clips_map = D.clips(root)
        with tempfile.TemporaryDirectory(prefix="broll-") as td:
            for idx, ent in enumerate(entries):
                src = D.media_path(root, clips_map[ent["clip"]], cfg, for_timeline=False)
                mid = (ent["start_s"] + ent["end_s"]) / 2.0
                jpg = Path(td) / f"{idx}.jpg"
                media.frame_at(src, mid, jpg, height=224)
                imgs.append(Image.open(jpg).convert("RGB"))
            vecs = model.encode(imgs, normalize_embeddings=True, show_progress_bar=False)
        np.save(npy_path, np.asarray(vecs, dtype=np.float32))
        mode = f"clip:{model_name}"
        outputs.append(npy_path)
    else:
        lg.info("sentence-transformers not installed; built keyword/notes index (install with `uv sync --extra broll` for CLIP)")

    io_atomic.write_json(idx_path, {"schema_version": 1, "mode": mode, "model": model_name, "entries": entries})
    S.finish(root, "broll_index", outputs=outputs, extra={"mode": mode, "entries": len(entries)})
    return {"summary": f"indexed {len(entries)} B-roll scene(s) ({mode})", "mode": mode, "entries": len(entries)}


def _query(root: Path, cfg: dict, text: str, top: int) -> dict[str, Any]:
    P = C.Paths(root)
    idx_path = P.analysis / "broll_index.json"
    npy_path = P.analysis / "broll_index.npy"
    if not idx_path.exists():
        raise cli.Exit(cli.ERROR, summary="broll_index.json not built yet; run broll_index.py first")
    doc = io_atomic.read_json(idx_path)
    entries = doc.get("entries", [])
    min_score = float(C.get(cfg, "review.min_broll_score", 0.25))

    scored: list[tuple[float, dict]] = []
    if doc.get("mode", "").startswith("clip:") and npy_path.exists():
        model = _load_clip(doc.get("model", "clip-ViT-B-32"))
        if model is not None:
            vecs = np.load(npy_path)
            qv = model.encode([text], normalize_embeddings=True, show_progress_bar=False)[0]
            sims = vecs @ qv
            for s, ent in zip(sims, entries):
                scored.append((round(float(s), 4), ent))
    if not scored:
        qtok = _tokens(text)
        for ent in entries:
            etok = _tokens(ent.get("text", ""))
            if not qtok or not etok:
                score = 0.0
            else:
                score = len(qtok & etok) / math.sqrt(len(qtok) * len(etok))
            scored.append((round(score, 4), ent))

    scored.sort(key=lambda x: x[0], reverse=True)
    hits = [
        {**ent, "score": sc, "below_threshold": sc < min_score}
        for sc, ent in scored[:top]
    ]
    return {"summary": f"{len(hits)} match(es) for '{text}'", "query": text, "min_broll_score": min_score, "matches": hits}


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    lg = log.get("broll_index", root, quiet=args.json)

    if args.query:
        return _query(root, cfg, args.query, args.top)

    cli.require_upstream(root, "broll_index", cfg, force=args.force)
    enabled = C.get(cfg, "stages.broll_index.enabled")
    if enabled is False:
        if not args.dry_run:
            S.finish(root, "broll_index", outputs=[], skipped=True)
        return {"summary": "broll_index disabled in project.json (skipped)", "skipped": True}
    return _build(root, cfg, lg, args.dry_run, args.force)


if __name__ == "__main__":
    ap = cli.parser(__doc__, stage="broll_index")
    ap.add_argument("--query", default=None, help="search the built B-roll index")
    ap.add_argument("--top", type=int, default=5, help="number of matches to return")
    cli.run(main, ap)
