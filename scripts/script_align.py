"""S6 edit-plan helper: align 01_raw/_support/script.md lines to transcript takes across clips.

Finds every recorded take of each script paragraph/sentence, ranks them, and flags
missing script lines or near-tie takes. Writes 03_analysis/script_alignment.json.
"""
from __future__ import annotations

import difflib
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, io_atomic, timecode as TC


def _norm_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def _parse_script(path: Path) -> list[dict]:
    raw = path.read_text(encoding="utf-8")
    lines = []
    for idx, block in enumerate(re.split(r"\n\s*\n", raw.strip())):
        clean = re.sub(r"^#+\s*", "", block.strip())
        clean = re.sub(r"\s+", " ", clean)
        if len(_norm_words(clean)) >= 3:
            lines.append({"line_index": idx, "text": clean, "tokens": _norm_words(clean)})
    return lines


def _find_matches(tokens: list[str], clip_id: str, words: list[dict], min_ratio: float = 0.52) -> list[dict]:
    if not tokens or not words:
        return []
    w_norm = [re.sub(r"[^a-z0-9']", "", w["w"].lower()) for w in words]
    n = len(tokens)
    step = max(1, n // 3)
    hits: list[dict] = []
    pos = 0
    while pos < len(w_norm):
        win_len = min(len(w_norm) - pos, int(n * 1.35) + 3)
        seg = w_norm[pos:pos + win_len]
        r = difflib.SequenceMatcher(None, tokens, seg).ratio()
        if r >= min_ratio:
            # Refine window bounds
            end_i = min(len(words) - 1, pos + n - 1)
            best_r, best_end = r, end_i
            for cand_end in range(max(pos + 2, pos + int(n * 0.7)), min(len(words), pos + int(n * 1.35) + 2)):
                cr = difflib.SequenceMatcher(None, tokens, w_norm[pos:cand_end]).ratio()
                if cr > best_r:
                    best_r, best_end = cr, cand_end - 1
            chunk = words[pos:best_end + 1]
            avg_conf = sum(w.get("conf", 1.0) for w in chunk) / max(1, len(chunk))
            hits.append({
                "clip": clip_id,
                "in_word": chunk[0]["i"],
                "out_word": chunk[-1]["i"],
                "time_hint": TC.hms(chunk[0]["s"]),
                "similarity": round(best_r, 3),
                "avg_conf": round(avg_conf, 3),
                "score": round(0.7 * best_r + 0.3 * avg_conf, 3),
                "text": " ".join(w["w"] for w in chunk),
            })
            pos = best_end + 1
        else:
            pos += step
    return hits


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)

    script_rel = args.script or C.get(cfg, "brief.script_path") or "01_raw/_support/script.md"
    script_path = Path(script_rel) if Path(script_rel).is_absolute() else root / script_rel
    if not script_path.exists():
        # Auto-discover any .md/.txt in 01_raw/_support/
        cands = list(P.support.glob("*.md")) + list(P.support.glob("*.txt")) if P.support.exists() else []
        if not cands:
            return {"summary": "no script found in 01_raw/_support/ (skipped)", "skipped": True}
        script_path = cands[0]

    script_lines = _parse_script(script_path)
    margin = float(C.get(cfg, "review.take_margin", 0.08))
    clip_words = {cid: D.words(root, cid, prefer_clean=True)
                  for cid in D.clips(root) if P.words(cid).exists()}

    aligned: list[dict[str, Any]] = []
    missing = 0
    for sl in script_lines:
        matches: list[dict] = []
        for cid, ws in clip_words.items():
            matches.extend(_find_matches(sl["tokens"], cid, ws))
        matches.sort(key=lambda m: m["score"], reverse=True)
        ambiguous = len(matches) > 1 and (matches[0]["score"] - matches[1]["score"]) < margin
        if not matches:
            missing += 1
        aligned.append({
            "line_index": sl["line_index"],
            "script_text": sl["text"],
            "best": matches[0] if matches else None,
            "ambiguous": ambiguous,
            "takes": matches[:5],
        })

    out_path = P.analysis / "script_alignment.json"
    if not args.dry_run:
        io_atomic.write_json(out_path, {
            "schema_version": 1, "script": str(script_path.relative_to(root) if script_path.is_relative_to(root) else script_path),
            "lines": aligned,
        })

    return {
        "summary": f"aligned {len(aligned) - missing}/{len(aligned)} script line(s) ({missing} unrecorded)",
        "script": str(script_path),
        "missing_lines": missing,
        "output": str(out_path),
    }


if __name__ == "__main__":
    ap = cli.parser(__doc__, stage="edit_plan")
    ap.add_argument("--script", default=None, help="path to script.md (default: project.json brief.script_path)")
    cli.run(main, ap)
