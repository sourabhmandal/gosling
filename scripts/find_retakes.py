"""S6 edit-plan helper: detect repeated lines / retakes and score takes.

Splits transcripts into phrase-level segments (at sentence boundaries or pauses >= 0.7s),
fuzzy-matches repeated openings/phrases across adjacent or nearby segments, scores each take
on cleanliness (low filler ratio), confidence, completeness, and recency, and flags near-ties
(gap < review.take_margin) for the Editor / review queue.
"""
from __future__ import annotations

import difflib
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, io_atomic, review as R, timecode as TC

FILLERS = {"um", "uh", "erm", "er", "ah", "hmm", "mm"}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", text.lower())).strip()


def _segment_phrases(words: list[dict], pause_s: float = 0.75) -> list[dict]:
    if not words:
        return []
    segs: list[dict] = []
    start = 0
    for i, w in enumerate(words):
        end_sent = w["w"].endswith((".", "?", "!"))
        next_gap = (words[i + 1]["s"] - w["e"]) if i + 1 < len(words) else 99.0
        if (end_sent and (i - start + 1) >= 3) or next_gap >= pause_s or i == len(words) - 1:
            chunk = words[start:i + 1]
            txt = " ".join(x["w"] for x in chunk)
            segs.append({
                "in_word": chunk[0]["i"],
                "out_word": chunk[-1]["i"],
                "start_s": chunk[0]["s"],
                "end_s": chunk[-1]["e"],
                "text": txt,
                "norm": _norm(txt),
                "words": chunk,
            })
            start = i + 1
    return segs


def _score_take(seg: dict, pos_in_group: int, group_len: int) -> float:
    ws = seg["words"]
    n = max(1, len(ws))
    avg_conf = sum(w.get("conf", 1.0) for w in ws) / n
    filler_cnt = sum(1 for w in ws if _norm(w["w"]) in FILLERS)
    cleanliness = max(0.0, 1.0 - (filler_cnt / n) * 2.5)
    complete = 1.0 if seg["text"].rstrip().endswith((".", "?", "!")) else 0.75
    # Later takes tend to be cleaner / more confident
    recency = 0.85 + 0.15 * (pos_in_group / max(1, group_len - 1)) if group_len > 1 else 1.0
    return round(0.35 * avg_conf + 0.30 * cleanliness + 0.20 * complete + 0.15 * recency, 3)


def _similar(a: str, b: str) -> float:
    aw, bw = a.split(), b.split()
    if len(aw) < 3 or len(bw) < 3:
        return 0.0
    # Compare both full phrase and opening 6 words (false start + full retake)
    r_full = difflib.SequenceMatcher(None, aw, bw).ratio()
    k = min(6, len(aw), len(bw))
    r_head = difflib.SequenceMatcher(None, aw[:k], bw[:k]).ratio() if k >= 3 else 0.0
    return max(r_full, r_head * 0.95)


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    margin = float(C.get(cfg, "review.take_margin", 0.08))
    only = cli.only_set(args)

    clip_ids = [cid for cid in D.clips(root) if P.words(cid).exists() and (not only or cid in only)]
    all_groups: list[dict[str, Any]] = []
    review_added = 0

    for cid in clip_ids:
        ws = D.words(root, cid, prefer_clean=True)
        segs = _segment_phrases(ws)
        used: set[int] = set()
        for i, s in enumerate(segs):
            if i in used or len(s["norm"].split()) < 3:
                continue
            grp = [i]
            # Look ahead up to 6 phrases for retakes
            for j in range(i + 1, min(len(segs), i + 7)):
                if j in used:
                    continue
                if _similar(s["norm"], segs[j]["norm"]) >= args.min_sim:
                    grp.append(j)
            if len(grp) > 1:
                used.update(grp)
                takes = []
                for pos, idx in enumerate(grp):
                    sg = segs[idx]
                    sc = _score_take(sg, pos, len(grp))
                    takes.append({
                        "take": pos + 1,
                        "in_word": sg["in_word"],
                        "out_word": sg["out_word"],
                        "time_hint": TC.hms(sg["start_s"]),
                        "dur_s": round(sg["end_s"] - sg["start_s"], 2),
                        "score": sc,
                        "text": sg["text"],
                    })
                ranked = sorted(takes, key=lambda t: t["score"], reverse=True)
                gap = round(ranked[0]["score"] - ranked[1]["score"], 3)
                ambiguous = gap < margin
                entry = {
                    "clip": cid,
                    "best_take": ranked[0]["take"],
                    "score_gap": gap,
                    "ambiguous": ambiguous,
                    "takes": takes,
                }
                all_groups.append(entry)

                if ambiguous and args.queue_doubts and not args.dry_run:
                    t1, t2 = ranked[0], ranked[1]
                    R.add(root, cfg=cfg, stage="edit_plan", kind="ambiguous_take", severity="medium",
                          clip=cid, words=[t1["in_word"], t1["out_word"]], time_hint=t1["time_hint"],
                          question=f"Retake tie (gap {gap:.2f}) at {t1['time_hint']}: Take {t1['take']} vs Take {t2['take']}. Which one?",
                          options=[
                              {"key": "a", "label": f"Take {t1['take']} ({t1['time_hint']}, score {t1['score']}): {t1['text'][:80]}", "default": True},
                              {"key": "b", "label": f"Take {t2['take']} ({t2['time_hint']}, score {t2['score']}): {t2['text'][:80]}"},
                              {"key": "c", "label": "Keep both, I'll decide in Resolve"},
                          ],
                          evidence={"scores": {"a": t1["score"], "b": t2["score"]}, "takes": takes},
                          dedupe_key=f"retake:{cid}:{takes[0]['in_word']}")
                    review_added += 1

    out_path = P.analysis / "retakes.json"
    if not args.dry_run:
        io_atomic.write_json(out_path, {"schema_version": 1, "take_margin": margin, "groups": all_groups})

    amb_count = sum(1 for g in all_groups if g["ambiguous"])
    return {
        "summary": f"found {len(all_groups)} retake group(s) ({amb_count} ambiguous within margin {margin})",
        "groups": all_groups,
        "review_added": review_added,
        "output": str(out_path),
    }


if __name__ == "__main__":
    ap = cli.parser(__doc__, stage="edit_plan")
    ap.add_argument("--min-sim", type=float, default=0.62, help="minimum phrase similarity to group as retake")
    ap.add_argument("--queue-doubts", action="store_true", help="append ambiguous takes directly to review queue")
    cli.run(main, ap)
