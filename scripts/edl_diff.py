"""S11 revise helper: diff current 05_edl/edl.json against the latest backup in 05_edl/history/
(or between any two EDL JSON paths)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, io_atomic


def _cut_key(c: dict) -> str:
    return c.get("id") or f"{c.get('clip')}:{c.get('in_word', c.get('scene'))}-{c.get('out_word', c.get('scenes'))}"


def main(args):
    root = cli.root_of(args)
    P = C.Paths(root)
    new_path = Path(args.new) if args.new else P.edl
    old_path = Path(args.old) if args.old else io_atomic.latest_backup(P.edl, P.history)

    if not new_path.exists():
        raise cli.Exit(cli.ERROR, summary=f"new EDL not found: {new_path}")
    if not old_path or not old_path.exists():
        return {"summary": "no previous EDL backup in 05_edl/history/ to diff against", "diff": {}}

    old = io_atomic.read_json(old_path)
    new = io_atomic.read_json(new_path)

    old_cuts = {_cut_key(c): c for c in old.get("cuts", [])}
    new_cuts = {_cut_key(c): c for c in new.get("cuts", [])}

    added = [new_cuts[k] for k in new_cuts if k not in old_cuts]
    removed = [old_cuts[k] for k in old_cuts if k not in new_cuts]
    changed = []
    for k in new_cuts:
        if k in old_cuts and new_cuts[k] != old_cuts[k]:
            changed.append({"id": k, "before": old_cuts[k], "after": new_cuts[k]})

    old_ch = [c.get("title") for c in old.get("chapters", [])]
    new_ch = [c.get("title") for c in new.get("chapters", [])]
    old_br = len(old.get("broll", []))
    new_br = len(new.get("broll", []))

    summary = (f"diff {old_path.name} -> {new_path.name}: "
               f"+{len(added)} cut(s), -{len(removed)} cut(s), ~{len(changed)} modified; "
               f"broll {old_br}->{new_br}; chapters {len(old_ch)}->{len(new_ch)}")
    if not args.json:
        print(summary)
        for c in removed:
            print(f"  - cut {_cut_key(c)}: {c.get('clip')} [{c.get('in_word', c.get('scene'))}..{c.get('out_word', c.get('scenes'))}] {c.get('note', '')}")
        for c in added:
            print(f"  + cut {_cut_key(c)}: {c.get('clip')} [{c.get('in_word', c.get('scene'))}..{c.get('out_word', c.get('scenes'))}] {c.get('note', '')}")
        for ch in changed:
            print(f"  ~ cut {ch['id']}: changed")
        return cli.OK

    return {
        "summary": summary,
        "old": str(old_path), "new": str(new_path),
        "cuts_added": added, "cuts_removed": removed, "cuts_changed": changed,
        "broll_delta": new_br - old_br,
        "chapters_before": old_ch, "chapters_after": new_ch,
    }


if __name__ == "__main__":
    ap = cli.parser(__doc__, stage="revise")
    ap.add_argument("--old", default=None, help="older EDL path (default: latest backup in 05_edl/history/)")
    ap.add_argument("--new", default=None, help="newer EDL path (default: 05_edl/edl.json)")
    cli.run(main, ap)
