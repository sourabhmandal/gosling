"""S3 analyze (3/4): build labeled contact sheets (03_analysis/<clip>.sheet_NN.jpg) from scenes.

Each tile shows scene index + timecode so the Analyst agent can inspect one clip at a time
without blowing context.
"""
from __future__ import annotations

import math
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, io_atomic, log, media, timecode as TC


def _build_sheets(src: Path, scenes: list[dict], out_dir: Path, cid: str, cols: int, kps: int,
                  max_rows: int = 5) -> list[Path]:
    tile_w, tile_h = 320, 180
    bar_h = 22
    samples: list[tuple[int, float]] = []
    for sc in scenes:
        s, e = float(sc["start_s"]), float(sc["end_s"])
        dur = max(0.05, e - s)
        for k in range(kps):
            frac = (k + 0.5) / kps
            samples.append((sc["index"], s + dur * frac))

    per_sheet = cols * max_rows
    sheets: list[Path] = []
    with tempfile.TemporaryDirectory(prefix="cs-") as td:
        tdir = Path(td)
        for sidx in range(0, len(samples), per_sheet):
            chunk = samples[sidx:sidx + per_sheet]
            rows = math.ceil(len(chunk) / cols)
            canvas = Image.new("RGB", (cols * tile_w, rows * (tile_h + bar_h)), (16, 16, 20))
            draw = ImageDraw.Draw(canvas)
            for idx, (scene_i, t_s) in enumerate(chunk):
                r, c = divmod(idx, cols)
                x, y = c * tile_w, r * (tile_h + bar_h)
                jpg = tdir / f"f_{sidx}_{idx}.jpg"
                try:
                    media.frame_at(src, t_s, jpg, height=tile_h)
                    with Image.open(jpg) as im:
                        im = im.convert("RGB")
                        im.thumbnail((tile_w, tile_h))
                        ox = x + (tile_w - im.width) // 2
                        oy = y + (tile_h - im.height) // 2
                        canvas.paste(im, (ox, oy))
                except Exception:
                    draw.rectangle([x, y, x + tile_w - 1, y + tile_h - 1], fill=(40, 20, 20))
                draw.rectangle([x, y + tile_h, x + tile_w - 1, y + tile_h + bar_h - 1], fill=(24, 24, 30))
                draw.text((x + 6, y + tile_h + 4), f"S{scene_i:02d}  {TC.hms(t_s)}", fill=(240, 240, 245))
            sheet_path = out_dir / f"{cid}.sheet_{len(sheets) + 1:02d}.jpg"
            canvas.save(sheet_path, "JPEG", quality=85)
            sheets.append(sheet_path)
    return sheets


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    lg = log.get("contact_sheet", root, quiet=args.json)
    acfg = C.stage_cfg(cfg, "analyze")
    cols = int(acfg.get("contact_sheet_cols", 6))
    kps = int(acfg.get("keyframes_per_scene", 1))
    only = cli.only_set(args)

    targets = [c for c in D.clips(root).values()
               if c.get("has_video") and c.get("role") != "still"
               and (not only or c["id"] in only)]

    created: dict[str, list[str]] = {}
    for c in targets:
        cid = c["id"]
        sc_path = P.scenes(cid)
        if not sc_path.exists():
            continue
        existing = P.sheets(cid)
        if existing and not args.force:
            created[cid] = [str(p.relative_to(root)) for p in existing]
            continue
        if args.dry_run:
            created[cid] = [f"03_analysis/{cid}.sheet_01.jpg"]
            continue
        scenes = io_atomic.read_json(sc_path).get("scenes", [])
        src = D.media_path(root, c, cfg, for_timeline=False)
        lg.info("building contact sheet(s) for %s (%d scenes)", cid, len(scenes))
        sheets = _build_sheets(src, scenes, P.analysis, cid, cols, kps)
        created[cid] = [str(p.relative_to(root)) for p in sheets]

    return {
        "summary": f"contact sheets ready for {len(created)} clip(s)",
        "sheets": created,
        "next": "Analyst views contact sheets one clip at a time, writes 03_analysis/<clip>.notes.json, then runs validate_notes.py",
    }


if __name__ == "__main__":
    cli.run(main, cli.parser(__doc__, stage="analyze"))
