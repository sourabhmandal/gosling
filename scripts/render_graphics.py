"""S9 graphics-render: render 05_edl/graphics.resolved.json items via the HyperFrames CLI.

Fills each template's HTML composition into a temporary build dir, runs the pinned HyperFrames CLI
(scripts/templates/hyperframes/package.json), caches by param hash, renders items in parallel
(capped by CPU cores), and writes 07_exports/graphics/<id>.mov + index.json.

If alpha_mode == 'chroma_key', renders against #00FF00 so Resolve Free can key it cleanly and
records `chroma_key: true` in index.json for IMPORT.md.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, hashing, io_atomic, log, media, stage as S, timecode as TC
from list_templates import load_templates


def _fill_template(html: str, item: dict, width: int, height: int, alpha_mode: str) -> str:
    p = item["params"]
    wants_alpha = bool(item.get("alpha", True))
    if not wants_alpha:
        canvas_bg = p.get("bg_color", "#0B0B0F")
    elif alpha_mode == "chroma_key":
        canvas_bg = "#00FF00"
    else:
        canvas_bg = "transparent"

    repls = {
        "{{WIDTH}}": str(width),
        "{{HEIGHT}}": str(height),
        "{{DURATION}}": f"{float(item['dur_s']):.3f}",
        "{{CANVAS_BG}}": canvas_bg,
        "{{ACCENT_COLOR}}": str(p.get("accent_color", "#FF5A1F")),
        "{{BG_COLOR}}": str(p.get("bg_color", "#0B0B0F")),
        "{{TEXT_COLOR}}": str(p.get("text_color", "#FFFFFF")),
        "{{FONT}}": str(p.get("font", "Inter, -apple-system, BlinkMacSystemFont, sans-serif")),
        "{{PARAMS_JSON}}": json.dumps(p, ensure_ascii=False),
    }
    out = html
    for k, v in repls.items():
        out = out.replace(k, v)
    return out


def _render_one(item: dict, tm_dir: Path, hf_dir: Path, out_file: Path,
                width: int, height: int, fps_int: int, fmt: str, alpha_mode: str,
                cmd_template: list[str]) -> tuple[str, bool, str | None]:
    gid = item["id"]
    entry_html = (tm_dir / "index.html").read_text(encoding="utf-8")
    rendered_html = _fill_template(entry_html, item, width, height, alpha_mode)

    with tempfile.TemporaryDirectory(prefix=f"hf-{gid}-") as td:
        tdir = Path(td)
        (tdir / "index.html").write_text(rendered_html, encoding="utf-8")
        out_file.parent.mkdir(parents=True, exist_ok=True)

        hf_bin = hf_dir / "node_modules" / ".bin" / "hyperframes"
        subs = {"dir": str(tdir), "format": fmt, "fps": str(fps_int), "output": str(out_file)}
        if hf_bin.exists() and cmd_template[:2] == ["npx", "--no-install"]:
            cmd = [str(hf_bin), *[tok.format(**subs) for tok in cmd_template[3:]]]
        else:
            cmd = [tok.format(**subs) for tok in cmd_template]

        full = media.caffeinated(cmd)
        p = subprocess.run(full, cwd=hf_dir, capture_output=True, text=True)
        if p.returncode != 0 or not out_file.exists():
            return gid, False, (p.stderr or p.stdout or f"exit {p.returncode}")[-800:]
    return gid, True, None


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    lg = log.get("graphics_render", root, quiet=args.json)
    cli.require_upstream(root, "graphics_render", cfg, force=args.force)

    if not P.graphics_resolved.exists():
        raise cli.Exit(cli.BLOCKED, summary="05_edl/graphics.resolved.json missing; run validate_graphics.py first")

    gdoc = io_atomic.read_json(P.graphics_resolved)
    items = gdoc.get("items", [])
    if not items:
        if not args.dry_run:
            idx_path = P.graphics_out / "index.json"
            io_atomic.write_json(idx_path, {"schema_version": 1, "items": []})
            S.finish(root, "graphics_render", outputs=[idx_path], skipped=True)
        return {"summary": "no graphics items to render (skipped)", "skipped": True}

    gcfg = C.stage_cfg(cfg, "graphics")
    hf_dir = P.templates_hf
    hf_bin = hf_dir / "node_modules" / ".bin" / "hyperframes"
    if not hf_bin.exists() and not args.dry_run:
        raise cli.Exit(
            cli.BLOCKED,
            summary="HyperFrames CLI is not installed in scripts/templates/hyperframes/",
            next=f"cd '{hf_dir}' && npm install && uv run python scripts/doctor.py --test-hyperframes",
        )

    width, height = C.get(cfg, "output.resolution", [1920, 1080])
    fps_int = round(float(TC.parse_fps(gdoc.get("fps", C.get(cfg, "output.fps", 30)))))
    alpha_mode = gcfg.get("alpha_mode", "alpha")
    fmt = gcfg.get("format", "mov")
    ext = "mov" if fmt == "mov" else fmt
    cmd_template = gcfg.get("render_cmd") or [
        "npx", "--no-install", "hyperframes", "render", "{dir}", "--format", "{format}", "--fps", "{fps}", "--output", "{output}"
    ]
    templates = load_templates(root)
    only = cli.only_set(args)

    idx_path = P.graphics_out / "index.json"
    prev_idx = {x["id"]: x for x in (io_atomic.read_json(idx_path, default={}) or {}).get("items", [])}

    to_render: list[tuple[dict, str, Path]] = []
    cached: list[str] = []
    index_entries: dict[str, dict] = {}

    for it in items:
        gid = it["id"]
        if only and gid not in only:
            if gid in prev_idx:
                index_entries[gid] = prev_idx[gid]
            continue
        phash = hashing.json_hash([it["template"], it["params"], it["dur_s"], width, height, fps_int, alpha_mode, fmt])
        out_file = P.graphics_out / f"{gid}.{ext}"
        prev = prev_idx.get(gid)
        if prev and prev.get("param_hash") == phash and out_file.exists() and not args.force:
            cached.append(gid)
            index_entries[gid] = prev
            continue
        to_render.append((it, phash, out_file))

    if args.dry_run:
        return {
            "summary": f"dry-run: would render {len(to_render)} graphic(s), {len(cached)} cached",
            "would_render": [it["id"] for it, _, _ in to_render], "cached": cached,
        }

    max_workers = int(gcfg.get("max_parallel") or max(1, min(4, (os.cpu_count() or 2) // 2)))
    rendered, failed = [], {}

    if to_render:
        lg.info("rendering %d graphic(s) via HyperFrames (workers=%d, mode=%s)", len(to_render), max_workers, alpha_mode)
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = {}
            for it, phash, out_file in to_render:
                tm_dir = Path(templates[it["template"]]["_dir"])
                futs[pool.submit(_render_one, it, tm_dir, hf_dir, out_file, width, height, fps_int, fmt, alpha_mode, cmd_template)] = (it, phash, out_file)
            for fut in as_completed(futs):
                it, phash, out_file = futs[fut]
                gid, ok, err = fut.result()
                if ok:
                    rendered.append(gid)
                    index_entries[gid] = {
                        "id": gid,
                        "template": it["template"],
                        "path": str(out_file.resolve()),
                        "rel_path": str(out_file.relative_to(root)),
                        "tl_start_f": it["tl_start_f"],
                        "dur_f": it["dur_f"],
                        "dur_s": it["dur_s"],
                        "alpha_mode": alpha_mode if it.get("alpha", True) else "opaque",
                        "chroma_key": bool(it.get("alpha", True) and alpha_mode == "chroma_key"),
                        "param_hash": phash,
                    }
                else:
                    failed[gid] = err
                    lg.error("render failed for %s: %s", gid, err)

    ordered = [index_entries[it["id"]] for it in items if it["id"] in index_entries]
    io_atomic.write_json(idx_path, {"schema_version": 1, "alpha_mode": alpha_mode, "items": ordered})

    if failed:
        raise cli.Exit(
            cli.ERROR,
            summary=f"graphics render failed for {len(failed)} item(s): {', '.join(sorted(failed))}",
            rendered=rendered, cached=cached, failed=failed,
            errors=[f"{k}: {v}" for k, v in failed.items()],
            next=f"fix and retry only failed items: uv run python scripts/render_graphics.py --only {','.join(sorted(failed))}",
        )

    outputs = [idx_path] + [Path(x["path"]) for x in ordered]
    if not only:
        S.finish(root, "graphics_render", outputs=outputs, extra={"rendered": len(rendered), "cached": len(cached)})

    return {
        "summary": f"graphics rendered: {len(rendered)} new, {len(cached)} cached ({alpha_mode})",
        "rendered": rendered, "cached": cached, "index": str(idx_path),
        "next": "uv run python scripts/build_otio.py && uv run python scripts/resolve_handoff.py",
    }


if __name__ == "__main__":
    cli.run(main, cli.parser(__doc__, stage="graphics_render"))
