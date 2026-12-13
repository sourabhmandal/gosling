"""S7 review helper: extract JPEG thumbnails (03_analysis/review/<id>.jpg) for open review items."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, media, review as R


def _item_time_s(root: Path, item) -> float | None:
    if item.clip and item.words:
        try:
            ws = D.words(root, item.clip, prefer_clean=False)
            idx = max(0, min(len(ws) - 1, item.words[0]))
            return float(ws[idx]["s"])
        except Exception:
            pass
    if item.evidence:
        for k in ("t_s", "start_s", "s"):
            if k in item.evidence:
                return float(item.evidence[k])
    if item.time_hint:
        parts = [int(x) for x in item.time_hint.split(":") if x.isdigit()]
        if len(parts) == 3:
            return parts[0] * 3600 + parts[1] * 60 + parts[2]
    return None


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    P.review_dir.mkdir(parents=True, exist_ok=True)
    clips_map = D.clips(root)
    q = R.load(root)
    only = cli.only_set(args)

    made, skipped = [], []
    for it in q.items:
        if it.status not in R.OPEN:
            continue
        if only and it.id not in only:
            continue
        if not it.clip or it.clip not in clips_map or not clips_map[it.clip].get("has_video"):
            continue
        dst = P.review_dir / f"{it.id}.jpg"
        if dst.exists() and not args.force:
            skipped.append(it.id)
            continue
        t_s = _item_time_s(root, it)
        if t_s is None:
            continue
        if not args.dry_run:
            src = D.media_path(root, clips_map[it.clip], cfg, for_timeline=False)
            if src.exists():
                media.frame_at(src, t_s, dst, height=360)
                it.evidence["thumb"] = str(dst.relative_to(root))
                made.append(it.id)
        else:
            made.append(it.id)

    if made and not args.dry_run:
        R.save(root, q)

    return {
        "summary": f"generated {len(made)} review thumbnail(s) ({len(skipped)} cached)",
        "generated": made, "cached": skipped,
    }


if __name__ == "__main__":
    cli.run(main, cli.parser(__doc__, stage="review"))
