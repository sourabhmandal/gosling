"""S11 optional roundtrip: read a timeline exported back from DaVinci Resolve in 06_timeline/roundtrip/
(.otio or .fcpxml), map V1 clips back to clip IDs and word indexes in 05_edl/edl.json,
and mark human-modified cuts with `locked: true` so future AI regenerations preserve them.
"""
from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

import opentimelineio as otio

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, io_atomic


def _url_to_path(url: str) -> Path:
    if url.startswith("file://"):
        return Path(unquote(urlparse(url).path))
    return Path(url)


def _time_to_words(words: list[dict], start_s: float, end_s: float) -> tuple[int, int] | None:
    in_w = next((w["i"] for w in words if w["e"] >= start_s + 0.04), None)
    out_w = next((w["i"] for w in reversed(words) if w["s"] <= end_s - 0.04), None)
    if in_w is None or out_w is None or in_w > out_w:
        return None
    return in_w, out_w


def main(args):
    root = cli.root_of(args)
    P = C.Paths(root)

    if args.timeline:
        tl_path = Path(args.timeline)
    else:
        cands = sorted(list(P.roundtrip.glob("*.otio")) + list(P.roundtrip.glob("*.fcpxml")),
                       key=lambda p: p.stat().st_mtime) if P.roundtrip.exists() else []
        if not cands:
            raise cli.Exit(cli.ERROR, summary="no .otio or .fcpxml timeline found in 06_timeline/roundtrip/",
                           next="Export timeline from Resolve into 06_timeline/roundtrip/ first")
        tl_path = cands[-1]

    tl = otio.adapters.read_from_file(str(tl_path))
    clips_map = D.clips(root)
    by_name = {Path(c["path"]).name: cid for cid, c in clips_map.items()}
    by_path = {str(Path(c["path"]).resolve()): cid for cid, c in clips_map.items()}

    vtracks = [t for t in tl.tracks if t.kind == otio.schema.TrackKind.Video]
    if not vtracks:
        raise cli.Exit(cli.ERROR, summary=f"no video tracks found in {tl_path}")

    existing_edl = io_atomic.read_json(P.edl, default={"schema_version": 1, "title": tl.name or "main", "cuts": []})
    old_ranges = {(c.get("clip"), c.get("in_word"), c.get("out_word")) for c in existing_edl.get("cuts", [])}

    synced_cuts = []
    locked_count = 0
    for idx, item in enumerate(vtracks[0]):
        if not isinstance(item, otio.schema.Clip):
            continue
        ref = item.media_reference
        url = getattr(ref, "target_url", "") or ""
        p = _url_to_path(url)
        cid = by_path.get(str(p.resolve())) or by_name.get(p.name)
        if not cid or not P.words(cid).exists():
            continue
        sr = item.source_range
        if not sr:
            continue
        ar = getattr(ref, "available_range", None)
        tc_offset_s = ar.start_time.to_seconds() if ar else 0.0
        s0 = max(0.0, sr.start_time.to_seconds() - tc_offset_s)
        s1 = s0 + sr.duration.to_seconds()
        wr = _time_to_words(D.words(root, cid, prefer_clean=True), s0, s1)
        if not wr:
            continue
        is_manual = (cid, wr[0], wr[1]) not in old_ranges
        if is_manual:
            locked_count += 1
        synced_cuts.append({
            "id": f"c{idx + 1:03d}",
            "clip": cid,
            "in_word": wr[0],
            "out_word": wr[1],
            "role": "body",
            "locked": is_manual,
            "note": "manual Resolve edit (synced)" if is_manual else "synced from Resolve",
        })

    if not args.dry_run:
        if P.edl.exists():
            io_atomic.backup(P.edl, P.history)
        existing_edl["cuts"] = synced_cuts
        io_atomic.write_json(P.edl, existing_edl)

    return {
        "summary": f"synced {len(synced_cuts)} cut(s) from {tl_path.name} ({locked_count} manual edits locked)",
        "source_timeline": str(tl_path),
        "cuts": len(synced_cuts),
        "locked": locked_count,
        "next": "uv run python scripts/validate_edl.py --fix",
    }


if __name__ == "__main__":
    ap = cli.parser(__doc__, stage="revise")
    ap.add_argument("timeline", nargs="?", default=None, help="path to exported .otio or .fcpxml (default: latest in 06_timeline/roundtrip/)")
    cli.run(main, ap)
