"""S10 timeline-build helper: verify source paths in manifest.json and relink moved/renamed files.

Matching order when --search DIR is given:
  1. Stable clip ID match (filename slug + hash)
  2. Filename + duration match (within 0.2s)
  3. Content hash match (quick_hash)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, hashing, io_atomic, media


def _index_search_dir(search_dir: Path) -> list[Path]:
    return [p for p in sorted(search_dir.rglob("*")) if p.is_file() and not p.name.startswith(".")]


def main(args):
    root = cli.root_of(args)
    P = C.Paths(root)
    mdoc = D.manifest(root)
    clips = mdoc.get("clips", [])

    missing = [c for c in clips if c.get("status") == "ok" and not Path(c["path"]).exists()]
    if not missing:
        mdoc.setdefault("facts", {})["missing_paths_count"] = 0
        if not args.dry_run:
            io_atomic.write_json(P.manifest, mdoc)
        return {"summary": f"all {len(clips)} source file(s) exist", "missing": [], "relinked": []}

    search_dirs = [Path(d).expanduser().resolve() for d in (args.search or [])]
    if not search_dirs:
        mdoc.setdefault("facts", {})["missing_paths_count"] = len(missing)
        if not args.dry_run:
            io_atomic.write_json(P.manifest, mdoc)
        raise cli.Exit(
            cli.BLOCKED,
            summary=f"{len(missing)} source file(s) missing (drive unplugged or files moved?)",
            missing=[{"id": c["id"], "path": c["path"]} for c in missing],
            next="reconnect external drive or run: uv run python scripts/relink_media.py --search /Volumes/YourDrive",
        )

    candidates: list[Path] = []
    for sd in search_dirs:
        if sd.exists():
            candidates.extend(_index_search_dir(sd))

    by_name: dict[str, list[Path]] = {}
    for p in candidates:
        by_name.setdefault(p.name, []).append(p)

    relinked: list[dict[str, Any]] = []
    still_missing: list[dict[str, Any]] = []
    hash_cache: dict[Path, str] = {}

    def qhash(p: Path) -> str:
        if p not in hash_cache:
            hash_cache[p] = hashing.quick_hash(p, 12)
        return hash_cache[p]

    for c in missing:
        old_p = Path(c["path"])
        matched: tuple[Path, str] | None = None

        # 1. Exact clip ID match (same stem slug + 6-char hash)
        for cand in by_name.get(old_p.name, []):
            if hashing.clip_id(cand) == c["id"]:
                matched = (cand, "clip_id")
                break

        # 2. Filename + duration match
        if not matched:
            for cand in by_name.get(old_p.name, []):
                try:
                    pr = media.probe_summary(cand)
                    if abs(pr.get("duration_s", -99) - float(c.get("duration_s", 0))) <= 0.25:
                        matched = (cand, "filename+duration")
                        break
                except Exception:
                    pass

        # 3. Content hash match (handles renamed files)
        if not matched and c.get("hash"):
            for cand in candidates:
                if cand.stat().st_size == c.get("size") and qhash(cand) == c["hash"]:
                    matched = (cand, "content_hash")
                    break

        if matched:
            new_p, method = matched
            relinked.append({"id": c["id"], "old": c["path"], "new": str(new_p.resolve()), "method": method})
            c["path"] = str(new_p.resolve())
        else:
            still_missing.append({"id": c["id"], "path": c["path"]})

    mdoc.setdefault("facts", {})["missing_paths_count"] = len(still_missing)
    if not args.dry_run:
        io_atomic.write_json(P.manifest, mdoc)

    code = cli.OK if not still_missing else cli.BLOCKED
    return {
        "_code": code,
        "ok": code == cli.OK,
        "summary": f"relinked {len(relinked)} file(s), {len(still_missing)} still missing",
        "relinked": relinked,
        "missing": still_missing,
    }


if __name__ == "__main__":
    ap = cli.parser(__doc__, stage="timeline_build")
    ap.add_argument("--search", action="append", metavar="DIR", help="directory to search for moved/renamed originals (repeatable)")
    cli.run(main, ap)
