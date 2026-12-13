"""Write answers and config values to project.json (and optionally global preferences).

Examples:
    uv run python scripts/config_set.py --answer video_type 0
    uv run python scripts/config_set.py --answer language en --global
    uv run python scripts/config_set.py brief.target_minutes 8
    uv run python scripts/config_set.py preferences.glossary '["HyperFrames","DaVinci Resolve"]'
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, questions as Q, stage as S


def _parse_value(raw: str) -> Any:
    s = raw.strip()
    if s in ("true", "false", "null") or (s[:1] in "[{\"" and s[-1:] in "]}\""):
        try:
            return json.loads(s)
        except ValueError:
            pass
    try:
        if "." in s:
            return float(s)
        return int(s)
    except ValueError:
        return raw


def _stale_after(root: Path, cfg_before: dict, cfg_after: dict) -> list[str]:
    out = []
    for st in S.topo(cfg_after):
        if cfg_before.get("status", {}).get(st, {}).get("ok"):
            if S.config_hash(cfg_before, st) != S.config_hash(cfg_after, st):
                out.append(st)
    return out


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    before = json.loads(json.dumps(cfg))
    sets: dict[str, Any] = {}
    followups: list[str] = []
    remember_offer: list[str] = []

    if args.answer:
        bank = Q.by_id(root)
        for qid, raw_ans in args.answer:
            if qid not in bank:
                raise cli.Exit(cli.USAGE, summary=f"unknown question id: {qid}")
            q = bank[qid]
            val = _parse_value(raw_ans) if q.type in ("map", "list", "number", "boolean") else raw_ans
            s, fups = Q.resolve_answer(q, val)
            sets.update(s)
            followups.extend(fups)
            if q.remember_scope == "global":
                remember_offer.extend(s.keys())

    if args.key is not None:
        if args.value is None:
            raise cli.Exit(cli.USAGE, summary="provide both <key> and <value>, or use --answer <id> <val>")
        sets[args.key] = _parse_value(args.value)

    if not sets:
        raise cli.Exit(cli.USAGE, summary="nothing to set; pass <key> <value> or --answer <id> <choice>")

    for path, val in sets.items():
        if args.merge and isinstance(val, dict) and isinstance(C.get(cfg, path), dict):
            C.set_(cfg, path, C.deep_merge(C.get(cfg, path), val))
        elif args.merge and isinstance(val, list) and isinstance(C.get(cfg, path), list):
            cur = list(C.get(cfg, path))
            for item in val:
                if item not in cur:
                    cur.append(item)
            C.set_(cfg, path, cur)
        else:
            C.set_(cfg, path, val)

    stale = _stale_after(root, before, cfg)
    if not args.dry_run:
        C.save_project(root, cfg)
        if args.save_global:
            for path, val in sets.items():
                C.set_global(path, val)

    fup_questions = []
    if followups:
        bank = Q.by_id(root)
        facts = Q.facts(root)
        for fid in followups:
            if fid in bank and Q.is_open(bank[fid], cfg, facts):
                qd = bank[fid].model_dump(mode="json", exclude_none=True)
                qd["text"] = Q.render_text(bank[fid].text, cfg, facts)
                fup_questions.append(qd)

    return {
        "summary": f"updated {len(sets)} setting(s)" + (" (+ saved globally)" if args.save_global else ""),
        "updated": sets,
        "stale_stages": stale,
        "followups": fup_questions,
        "offer_global": sorted(set(remember_offer)) if not args.save_global and C.get(cfg, "preferences.remember_answers_globally") == "ask" else [],
    }


if __name__ == "__main__":
    ap = cli.parser(__doc__)
    ap.add_argument("key", nargs="?", help="dotted config path in project.json")
    ap.add_argument("value", nargs="?", help="value (JSON or plain string)")
    ap.add_argument("--answer", nargs=2, action="append", metavar=("QID", "VALUE"),
                    help="answer a question from prompts/questions.json (repeatable)")
    ap.add_argument("--global", dest="save_global", action="store_true",
                    help="also save to ~/.config/agentic-edit/preferences.json")
    ap.add_argument("--merge", action="store_true", help="merge dict/list values instead of replacing")
    cli.run(main, ap)
