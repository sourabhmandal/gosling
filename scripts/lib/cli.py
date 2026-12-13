"""Shared CLI contract for every script: JSON in, JSON out, exit code.

Flags on every tool:  --root DIR  --only ID[,ID]  --force  --dry-run  --json
Exit codes:
    0 OK            1 error / validation failed (fix and re-run)
    2 usage error   3 needs human answers (questions or review items)   4 blocked (deps / gates)
With --json, stdout carries exactly one JSON object: {"ok", "stage", "summary", ...}.
Human-readable progress goes to stderr and to 03_analysis/_logs/.
"""
from __future__ import annotations

import argparse
import json
import sys
import traceback
from pathlib import Path
from typing import Any, Callable

from . import config as C

OK, ERROR, USAGE, NEEDS_INPUT, BLOCKED = 0, 1, 2, 3, 4


class Exit(Exception):
    """Raise to stop with a structured result: raise cli.Exit(NEEDS_INPUT, summary=..., questions=[...])"""

    def __init__(self, code: int, **payload: Any):
        super().__init__(payload.get("summary", ""))
        self.code = code
        self.payload = payload


def parser(description: str, stage: str | None = None) -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=description,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=None, help="project root (default: nearest dir with project.json)")
    ap.add_argument("--only", default=None, help="comma-separated clip/item ids to process")
    ap.add_argument("--force", action="store_true", help="redo work even if outputs are up to date")
    ap.add_argument("--dry-run", action="store_true", help="report what would happen, write nothing")
    ap.add_argument("--json", action="store_true", help="machine-readable result on stdout")
    ap.set_defaults(_stage=stage)
    return ap


def root_of(args: argparse.Namespace) -> Path:
    return C.find_root(args.root)


def only_set(args: argparse.Namespace) -> set[str] | None:
    return {x.strip() for x in args.only.split(",") if x.strip()} if getattr(args, "only", None) else None


def emit(args: argparse.Namespace, result: dict[str, Any], code: int = OK) -> int:
    result.setdefault("ok", code == OK)
    if getattr(args, "_stage", None):
        result.setdefault("stage", args._stage)
    if getattr(args, "json", False):
        print(json.dumps(result, indent=1, ensure_ascii=False, default=str))
    else:
        _human(result, code)
    return code


def _human(r: dict[str, Any], code: int) -> None:
    tag = {OK: "OK", ERROR: "ERROR", USAGE: "USAGE", NEEDS_INPUT: "NEEDS INPUT", BLOCKED: "BLOCKED"}.get(code, str(code))
    print(f"{tag}  {r.get('summary', '')}".rstrip())
    for key in ("errors", "problems"):
        for i, e in enumerate(r.get(key, []) or [], 1):
            print(f"  {i}. {e}")
    for w in r.get("warnings", []) or []:
        print(f"  warning: {w}")
    for q in r.get("questions", []) or []:
        qid = q.get("id") if isinstance(q, dict) else q
        text = q.get("text", "") if isinstance(q, dict) else ""
        print(f"  ? [{qid}] {text}")
    if r.get("review_added"):
        print(f"  review items added: {r['review_added']} (see: uv run python scripts/review.py present)")
    if r.get("next"):
        print(f"  next: {r['next']}")


def run(main: Callable[[argparse.Namespace], int | dict | None], ap: argparse.ArgumentParser) -> None:
    """Parse args, call main(args), map exceptions to exit codes. main may return a result dict (-> OK)."""
    args = ap.parse_args()
    try:
        res = main(args)
        if isinstance(res, dict):
            code = res.pop("_code", OK if res.get("ok", True) else ERROR)
            sys.exit(emit(args, res, code))
        sys.exit(res or OK)
    except Exit as e:
        sys.exit(emit(args, dict(e.payload), e.code))
    except FileNotFoundError as e:
        sys.exit(emit(args, {"summary": str(e), "errors": [str(e)]}, ERROR))
    except KeyboardInterrupt:
        sys.exit(emit(args, {"summary": "interrupted; re-run to resume (all stages are idempotent)"}, ERROR))
    except Exception as e:  # noqa: BLE001
        tb = traceback.format_exc()
        sys.stderr.write(tb)
        sys.exit(emit(args, {"summary": f"{type(e).__name__}: {e}", "errors": [str(e)]}, ERROR))


def require_answers(root: Path, stage: str, cfg: dict | None = None, apply_defaults: bool = True) -> None:
    """Stage entry gate: auto-apply defaults allowed by autonomy mode, then stop (exit 3) if
    blocking questions for this stage are still unanswered."""
    from . import questions
    p = questions.plan(root, stage, cfg)
    if apply_defaults and p["auto"]:
        questions.apply_auto(root, p["auto"])
    blocking = [q for q in p["ask"] if q.get("blocking")]
    if blocking:
        raise Exit(NEEDS_INPUT, summary=f"{len(blocking)} blocking question(s) for '{stage}' must be answered first",
                   questions=blocking,
                   next="ask the human, then: uv run python scripts/config_set.py --answer <id> <choice>")


def require_upstream(root: Path, stage: str, cfg: dict | None = None, force: bool = False) -> None:
    from . import stage as S
    probs = S.require(root, stage, cfg)
    if probs and not force:
        raise Exit(BLOCKED, summary=f"'{stage}' is blocked by upstream stages", problems=probs,
                   next="uv run python scripts/status.py")
