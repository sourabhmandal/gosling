"""Pipeline status, stale detection, next runnable stage(s), and review queue counts."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, review as R, stage as S


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    ss = S.states(root, cfg)
    order = S.chain_to(cfg, args.target) if args.target else S.topo(cfg)
    filtered = {k: ss[k] for k in order if k in ss}
    run_next = [s for s in S.runnable(root, cfg) if s in filtered]
    stale = [s for s in order if filtered.get(s, {}).get("state") == "stale"]
    rev = R.counts(root)

    lines = []
    for s in order:
        st = filtered[s]
        why = f" ({'; '.join(st['reasons'])})" if st["reasons"] else ""
        lines.append(f"  {s:16s} {st['state']:10s}{why}")

    summary = (f"{cfg.get('name', root.name)} | next: {', '.join(run_next) or 'none'} | "
               f"stale: {len(stale)} | review pending: {rev['pending']} (high: {rev['pending_high']})")
    if not args.json:
        print(summary)
        for ln in lines:
            print(ln)
        return cli.OK

    return {
        "summary": summary,
        "project": cfg.get("name"),
        "autonomy": C.get(cfg, "preferences.autonomy") or "guided",
        "video_type": C.get(cfg, "brief.video_type"),
        "order": order,
        "stages": filtered,
        "next_runnable": run_next,
        "stale": stale,
        "review": rev,
    }


if __name__ == "__main__":
    ap = cli.parser(__doc__)
    ap.add_argument("--target", default=None, help="compute minimal dependency chain for a single stage")
    cli.run(main, ap)
