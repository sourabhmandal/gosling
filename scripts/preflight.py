"""Ask rule & preflight: collect unanswered questions for a stage and auto-apply defaults.

Exit codes:
    0  ready to run (no unanswered questions, or all non-blocking defaults applied)
    3  questions need human answers before running the stage
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, questions as Q


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    p = Q.plan(root, args.stage, cfg)
    if args.apply_defaults and p["auto"] and not args.dry_run:
        Q.apply_auto(root, p["auto"])
        cfg = C.load_project(root)
        p = Q.plan(root, args.stage, cfg)

    ask = p["ask"]
    if args.blocking_only:
        ask = [q for q in ask if q.get("blocking")]

    code = cli.NEEDS_INPUT if ask else cli.OK
    summary = (f"{len(ask)} question(s) to ask for '{args.stage}' ({p['blocking_open']} blocking)"
               if ask else f"preflight ready for '{args.stage}'")
    return {
        "_code": code,
        "ok": code == cli.OK,
        "stage": args.stage,
        "summary": summary,
        "autonomy": p["autonomy"],
        "ask_mode": p["ask_mode"],
        "questions": ask,
        "auto_applied": p["auto"],
        "blocking_open": p["blocking_open"],
        "next": f"answer via: uv run python scripts/config_set.py --answer <id> <choice>" if ask else None,
    }


if __name__ == "__main__":
    ap = cli.parser(__doc__)
    ap.add_argument("stage", help="stage name (project_init, ingest, transcribe, analyze, captions, broll_index, edit_plan, graphics_plan, timeline_build)")
    ap.add_argument("--no-apply-defaults", dest="apply_defaults", action="store_false",
                    help="do not auto-apply defaults permitted by autonomy mode")
    ap.add_argument("--blocking-only", action="store_true", help="only return blocking questions")
    cli.run(main, ap)
