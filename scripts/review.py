"""S7 review: manage the central review queue (03_analysis/review/queue.json).

Subcommands:
    summary                     counts by status, severity, stage
    list [--all] [--stage S]    list items
    present [--include-deferred] [--severity high]   next batch (<= review.batch_size) sorted by severity
    add --stage S --kind K --question Q [--options JSON] ...
    resolve <id> <option_key> [--note TEXT]
    resolve --accept-recommended [--stage S] [--severity high]
    defer <id> [<id> ...]
    apply                       apply resolved items to edl.json / graphics.json / glossary & re-validate
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, io_atomic, review as R, stage as S, timecode as TC


def _apply_op(root: Path, op: dict[str, Any], edl: dict | None, gfx: dict | None) -> tuple[bool, bool, str]:
    """Execute one structured resolution op. Returns (edl_changed, gfx_changed, description)."""
    kind = op.get("op")
    if kind == "glossary_add" and op.get("term"):
        cfg = C.load_project(root)
        g = list(C.get(cfg, "preferences.glossary", []) or [])
        if op["term"] not in g:
            g.append(op["term"])
            C.set_(cfg, "preferences.glossary", g)
            C.save_project(root, cfg)
        return False, False, f"added '{op['term']}' to glossary"

    if kind == "config_set" and op.get("path"):
        cfg = C.load_project(root)
        C.set_(cfg, op["path"], op.get("value"))
        C.save_project(root, cfg)
        return False, False, f"set {op['path']}={op.get('value')!r}"

    if edl is not None:
        if kind == "drop_cut" and op.get("cut_id"):
            before = len(edl.get("cuts", []))
            edl["cuts"] = [c for c in edl.get("cuts", []) if c.get("id") != op["cut_id"]]
            return len(edl["cuts"]) != before, False, f"dropped cut {op['cut_id']}"
        if kind == "replace_cut" and op.get("cut_id") and op.get("cut"):
            for i, c in enumerate(edl.get("cuts", [])):
                if c.get("id") == op["cut_id"]:
                    edl["cuts"][i] = {**c, **op["cut"], "review": None}
                    return True, False, f"replaced cut {op['cut_id']}"
        if kind == "drop_broll" and op.get("broll_id"):
            before = len(edl.get("broll", []))
            edl["broll"] = [b for b in edl.get("broll", []) if b.get("id") != op["broll_id"]]
            return len(edl["broll"]) != before, False, f"dropped broll {op['broll_id']}"
        if kind == "clear_review_ref" and op.get("review_id"):
            changed = False
            for coll in ("cuts", "broll"):
                for item in edl.get(coll, []):
                    if item.get("review") == op["review_id"]:
                        item.pop("review", None)
                        changed = True
            return changed, False, f"cleared review ref {op['review_id']}"

    if gfx is not None and kind == "drop_graphic" and op.get("graphic_id"):
        before = len(gfx.get("items", []))
        gfx["items"] = [g for g in gfx.get("items", []) if g.get("id") != op["graphic_id"]]
        return False, len(gfx["items"]) != before, f"dropped graphic {op['graphic_id']}"

    return False, False, f"no-op ({kind})"


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    cmd = args.cmd

    if cmd == "summary":
        c = R.counts(root)
        return {
            "summary": f"review queue: {c['pending']} pending ({c['pending_high']} high), {c['deferred']} deferred, {c['resolved_unapplied']} awaiting apply",
            **c,
        }

    if cmd == "list":
        q = R.load(root)
        items = q.items
        if not args.all:
            items = [it for it in items if it.status in R.OPEN]
        if args.stage:
            items = [it for it in items if it.stage == args.stage]
        if args.severity:
            items = [it for it in items if it.severity == args.severity]
        items = sorted(items, key=lambda it: (R.SEVERITY_ORDER[it.severity], it.id))
        return {
            "summary": f"{len(items)} review item(s)",
            "items": [it.model_dump(mode="json", exclude_none=True) for it in items],
        }

    if cmd == "present":
        q = R.load(root)
        batch_size = int(args.limit or C.get(cfg, "review.batch_size", 8))
        items = R.sorted_open(q, include_deferred=args.include_deferred)
        if args.stage:
            items = [it for it in items if it.stage == args.stage]
        if args.severity:
            items = [it for it in items if it.severity == args.severity]
        batch = items[:batch_size]
        presented = []
        for it in batch:
            rec = R.default_option(it)
            d = it.model_dump(mode="json", exclude_none=True)
            d["recommended"] = rec.key if rec else None
            # Attach thumbnail path if generated
            thumb = P.review_dir / f"{it.id}.jpg"
            if thumb.exists():
                d.setdefault("evidence", {})["thumb"] = str(thumb.relative_to(root))
            presented.append(d)

        if not args.json:
            if not presented:
                print("OK  no pending review items in this batch")
                return cli.OK
            print(f"Review batch ({len(presented)} of {len(items)} open; shortcuts: 'accept all recommended', 'only high', 'defer <id>'):")
            for d in presented:
                tc = f" @ {d['time_hint']}" if d.get("time_hint") else ""
                print(f"\n[{d['id']}] ({d['severity'].upper()} | {d['stage']}/{d['kind']}{tc})")
                print(f"  Q: {d['question']}")
                ev = d.get("evidence") or {}
                if ev.get("transcript"):
                    print(f"  Snippet: {ev['transcript'][:140]}")
                if ev.get("thumb"):
                    print(f"  Thumb:   {ev['thumb']}")
                for o in d.get("options", []):
                    star = " (recommended)" if o.get("default") else ""
                    print(f"    [{o['key']}] {o['label']}{star}")
            return cli.OK
        return {
            "summary": f"presenting {len(presented)} of {len(items)} open review item(s)",
            "total_open": len(items),
            "batch": presented,
        }

    if cmd == "add":
        opts = json.loads(args.options) if args.options else [
            {"key": "a", "label": "Accept proposed choice", "default": True},
            {"key": "b", "label": "Flag for manual fix in Resolve"},
        ]
        ev = json.loads(args.evidence) if args.evidence else {}
        words = [int(x) for x in args.words.split(",")] if args.words else None
        refs = [x.strip() for x in args.refs.split(",") if x.strip()] if args.refs else []
        if args.dry_run:
            return {"summary": f"dry-run: would add review item ({args.stage}/{args.kind})"}
        it = R.add(
            root, cfg=cfg, stage=args.stage, kind=args.kind, severity=args.severity,
            clip=args.clip, words=words, time_hint=args.time_hint, question=args.question,
            options=opts, evidence=ev, confidence=args.confidence, refs=refs, dedupe_key=args.dedupe_key,
        )
        return {"summary": f"added review item {it.id} ({it.status})", "item": it.model_dump(mode="json", exclude_none=True)}

    if cmd == "resolve":
        q = R.load(root)
        changed = []
        now = time.strftime("%Y-%m-%dT%H:%M:%S")
        if args.accept_recommended:
            for it in q.items:
                if it.status not in R.OPEN:
                    continue
                if args.stage and it.stage != args.stage:
                    continue
                if args.severity and it.severity != args.severity:
                    continue
                rec = R.default_option(it)
                if rec:
                    it.status = "resolved"
                    it.resolution = {"key": rec.key, "label": rec.label, "by": "human_accept_all", "at": now}
                    changed.append(it.id)
        else:
            if not args.item_id or not args.choice:
                raise cli.Exit(cli.USAGE, summary="pass <id> <option_key> or --accept-recommended")
            found = next((it for it in q.items if it.id == args.item_id), None)
            if not found:
                raise cli.Exit(cli.ERROR, summary=f"review item '{args.item_id}' not found")
            opt = next((o for o in found.options if o.key == args.choice), None)
            found.status = "resolved"
            found.resolution = {
                "key": opt.key if opt else args.choice,
                "label": opt.label if opt else args.choice,
                "note": args.note,
                "by": "human",
                "at": now,
            }
            changed.append(found.id)
        if not args.dry_run:
            R.save(root, q)
        return {"summary": f"resolved {len(changed)} item(s): {', '.join(changed)}", "resolved": changed,
                "next": "uv run python scripts/review.py apply"}

    if cmd == "defer":
        q = R.load(root)
        deferred = []
        for it in q.items:
            if it.id in set(args.ids) and it.status == "pending":
                if it.severity == "high":
                    raise cli.Exit(cli.BLOCKED, summary=f"cannot defer high-severity item {it.id}; resolve it first")
                it.status = "deferred"
                deferred.append(it.id)
        if not args.dry_run:
            R.save(root, q)
        return {"summary": f"deferred {len(deferred)} item(s)", "deferred": deferred}

    if cmd == "apply":
        q = R.load(root)
        edl = io_atomic.read_json(P.edl) if P.edl.exists() else None
        gfx = io_atomic.read_json(P.graphics) if P.graphics.exists() else None
        edl_dirty, gfx_dirty = False, False
        actions: list[str] = []
        applied_ids: list[str] = []

        for it in q.items:
            if it.status not in ("resolved", "auto_resolved"):
                continue
            res_key = (it.resolution or {}).get("key")
            opt = next((o for o in it.options if o.key == res_key), None)
            ops = list(opt.apply) if opt else []
            # Always clear EDL review ref once resolved
            ops.append({"op": "clear_review_ref", "review_id": it.id})
            for op in ops:
                e_ch, g_ch, desc = _apply_op(root, op, edl, gfx)
                edl_dirty |= e_ch
                gfx_dirty |= g_ch
                if desc and not desc.startswith("no-op"):
                    actions.append(f"{it.id}: {desc}")
            it.status = "applied"
            applied_ids.append(it.id)

        if not args.dry_run:
            if edl_dirty and edl is not None:
                io_atomic.backup(P.edl, P.history)
                io_atomic.write_json(P.edl, edl)
            if gfx_dirty and gfx is not None:
                io_atomic.backup(P.graphics, P.history)
                io_atomic.write_json(P.graphics, gfx)
            R.save(root, q)

            # Re-validate EDL if modified
            if edl_dirty:
                p = subprocess.run([sys.executable, str(Path(__file__).parent / "validate_edl.py"), "--root", str(root), "--fix"],
                                   capture_output=True, text=True)
                if p.returncode != 0:
                    raise cli.Exit(cli.ERROR, summary="applied review decisions broke EDL validation",
                                   errors=[(p.stdout or p.stderr or "").strip()])

            c = R.counts(root)
            if c["pending_high"] == 0:
                outs = [P.queue] + ([P.edl] if P.edl.exists() else [])
                S.finish(root, "review", outputs=outs, extra={"applied": len(applied_ids), "pending": c["pending"], "deferred": c["deferred"]})

        c = R.counts(root)
        return {
            "summary": f"applied {len(applied_ids)} resolution(s); remaining pending: {c['pending']} (high: {c['pending_high']})",
            "applied": applied_ids,
            "actions": actions,
            "remaining": c,
            "next": "uv run python scripts/status.py" if c["pending_high"] == 0 else "uv run python scripts/review.py present --severity high",
        }

    raise cli.Exit(cli.USAGE, summary=f"unknown subcommand: {cmd}")


if __name__ == "__main__":
    import argparse
    ap = cli.parser(__doc__, stage="review")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=argparse.SUPPRESS)
    common.add_argument("--only", default=argparse.SUPPRESS)
    common.add_argument("--force", action="store_true", default=argparse.SUPPRESS)
    common.add_argument("--dry-run", action="store_true", default=argparse.SUPPRESS)
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS)

    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("summary", parents=[common])

    p_list = sub.add_parser("list", parents=[common])
    p_list.add_argument("--all", action="store_true")
    p_list.add_argument("--stage", default=None)
    p_list.add_argument("--severity", choices=["high", "medium", "low"], default=None)

    p_pres = sub.add_parser("present", parents=[common])
    p_pres.add_argument("--include-deferred", action="store_true")
    p_pres.add_argument("--stage", default=None)
    p_pres.add_argument("--severity", choices=["high", "medium", "low"], default=None)
    p_pres.add_argument("--limit", type=int, default=None)

    p_add = sub.add_parser("add", parents=[common])
    p_add.add_argument("--stage", required=True)
    p_add.add_argument("--kind", required=True)
    p_add.add_argument("--question", required=True)
    p_add.add_argument("--severity", choices=["high", "medium", "low"], default="medium")
    p_add.add_argument("--clip", default=None)
    p_add.add_argument("--words", default=None, help="comma-separated word index range e.g. 412,468")
    p_add.add_argument("--time-hint", default=None)
    p_add.add_argument("--options", default=None, help="JSON list of {key, label, default?, apply?}")
    p_add.add_argument("--evidence", default=None, help="JSON dict")
    p_add.add_argument("--confidence", type=float, default=None)
    p_add.add_argument("--refs", default=None)
    p_add.add_argument("--dedupe-key", default=None)

    p_res = sub.add_parser("resolve", parents=[common])
    p_res.add_argument("item_id", nargs="?", default=None)
    p_res.add_argument("choice", nargs="?", default=None)
    p_res.add_argument("--note", default=None)
    p_res.add_argument("--accept-recommended", action="store_true")
    p_res.add_argument("--stage", default=None)
    p_res.add_argument("--severity", choices=["high", "medium", "low"], default=None)

    p_def = sub.add_parser("defer", parents=[common])
    p_def.add_argument("ids", nargs="+")

    sub.add_parser("apply", parents=[common])
    cli.run(main, ap)
