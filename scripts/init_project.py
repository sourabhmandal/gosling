"""Initialize a project scaffold, seed from global preferences, or --fork an existing project.

Examples:
    uv run python scripts/init_project.py
    uv run python scripts/init_project.py --name ep02
    uv run python scripts/init_project.py --fork ../ep02-short --aspect 9:16
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, io_atomic


def _copy_if_missing(src: Path, dst: Path, force: bool = False) -> bool:
    if dst.exists() and not force:
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return True


def _fork_project(src_root: Path, dst_root: Path, aspect: str | None, name: str | None, dry_run: bool) -> dict:
    src_cfg = C.load_project(src_root)
    dst_root = dst_root.expanduser().resolve()
    dst_P = C.Paths(dst_root)
    src_P = C.Paths(src_root)

    cfg = C.deep_merge(src_cfg, {})
    cfg["name"] = name or dst_root.name
    if aspect == "9:16":
        cfg["output"]["aspect"] = "9:16"
        cfg["output"]["resolution"] = [1080, 1920]
        cfg["brief"]["platform"] = "shorts"
    elif aspect == "16:9":
        cfg["output"]["aspect"] = "16:9"
        cfg["output"]["resolution"] = [1920, 1080]
    elif aspect == "1:1":
        cfg["output"]["aspect"] = "1:1"
        cfg["output"]["resolution"] = [1080, 1080]

    # Reuse upstream statuses (ingest, transcribe, analyze, captions, broll_index); clear edit & downstream
    keep_stages = {"ingest", "transcribe", "analyze", "captions", "broll_index"}
    cfg["status"] = {k: v for k, v in cfg.get("status", {}).items() if k in keep_stages}

    reused = []
    if not dry_run:
        dst_root.mkdir(parents=True, exist_ok=True)
        for d in [dst_P.edl_dir, dst_P.history, dst_P.timeline, dst_P.roundtrip, dst_P.graphics_out, dst_P.final]:
            d.mkdir(parents=True, exist_ok=True)
        # Symlink read-only raw & proxies; copy analysis & transcripts so review queue stays independent
        for rel in ("01_raw", "02_proxies", "04_transcripts"):
            s = src_root / rel
            d = dst_root / rel
            if s.exists() and not d.exists():
                d.symlink_to(s)
                reused.append(rel)
        # Copy 03_analysis except review/ and _logs/
        dst_P.analysis.mkdir(parents=True, exist_ok=True)
        dst_P.review_dir.mkdir(parents=True, exist_ok=True)
        dst_P.logs.mkdir(parents=True, exist_ok=True)
        if src_P.analysis.exists():
            for p in src_P.analysis.iterdir():
                if p.name in ("review", "_logs"):
                    continue
                target = dst_P.analysis / p.name
                if not target.exists():
                    target.symlink_to(p)
            reused.append("03_analysis")
        # Symlink scripts & prompts if not present so commands work inside fork
        for rel in ("scripts", "prompts", ".agents", "pyproject.toml", "uv.lock"):
            s = src_root / rel
            d = dst_root / rel
            if s.exists() and not d.exists():
                d.symlink_to(s)
        _copy_if_missing(C.TEMPLATES_DIR / "AGENTS.md", dst_root / "AGENTS.md")
        C.save_project(dst_root, cfg)

    return {
        "summary": f"forked project to {dst_root} (aspect {cfg['output']['aspect']}, reused {', '.join(reused) or 'none'})",
        "fork_root": str(dst_root),
        "aspect": cfg["output"]["aspect"],
        "resolution": cfg["output"]["resolution"],
        "reused": reused,
        "next": f"cd '{dst_root}' && uv run python scripts/status.py",
    }


def main(args):
    root = Path(args.root).expanduser().resolve() if args.root else Path.cwd().resolve()

    if args.fork:
        src = cli.root_of(args)
        return _fork_project(src, Path(args.fork), args.aspect, args.name, args.dry_run)

    P = C.Paths(root)
    created = []
    if not args.dry_run:
        for d in P.all_dirs():
            if not d.exists():
                d.mkdir(parents=True, exist_ok=True)
                created.append(str(d.relative_to(root)))

    # Build project.json seeded from global preferences
    existing = io_atomic.read_json(P.project) if P.project.exists() and not args.force else None
    if existing:
        cfg = C.deep_merge(C.template_project(), existing)
        project_action = "preserved (merged new defaults)"
    else:
        glob = C.load_global()
        cfg = C.deep_merge(C.template_project(), glob)
        cfg["name"] = args.name or root.name
        if args.aspect == "9:16":
            cfg["output"]["aspect"] = "9:16"
            cfg["output"]["resolution"] = [1080, 1920]
        project_action = "created"

    if not args.dry_run:
        C.save_project(root, cfg)
        if _copy_if_missing(C.TEMPLATES_DIR / "AGENTS.md", root / "AGENTS.md", force=args.force):
            created.append("AGENTS.md")
        gitignore = root / ".gitignore"
        if not gitignore.exists():
            src_gi = C.REPO_DIR / ".gitignore"
            if src_gi.exists():
                shutil.copy2(src_gi, gitignore)
                created.append(".gitignore")

    # Quick inventory of 01_raw
    raw_files = []
    if P.raw.exists():
        ign = set(C.get(cfg, "stages.ingest.ignore", [".DS_Store", "._*"]))
        for p in sorted(P.raw.rglob("*")):
            if p.is_file() and not p.name.startswith(".") and "_support" not in p.parts:
                raw_files.append(str(p.relative_to(root)))

    return {
        "summary": f"project '{cfg['name']}' {project_action} at {root} ({len(raw_files)} raw file(s) found)",
        "root": str(root),
        "project_action": project_action,
        "created": created,
        "raw_files_count": len(raw_files),
        "global_prefs_loaded": C.GLOBAL_PREFS.exists(),
        "next": "uv run python scripts/doctor.py && uv run python scripts/preflight.py project_init --json",
    }


if __name__ == "__main__":
    ap = cli.parser(__doc__, stage="project_init")
    ap.add_argument("--name", default=None, help="project name (default: folder name)")
    ap.add_argument("--fork", default=None, metavar="DEST", help="fork current project into DEST reusing transcripts & analysis")
    ap.add_argument("--aspect", choices=["16:9", "9:16", "1:1"], default=None, help="output aspect ratio")
    cli.run(main, ap)
