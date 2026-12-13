"""Windowed / chunked transcript reader for the Captions Editor and Editor agents.

Keeps context clean on long footage. Prints words as `i:word` with timecode markers,
optional speaker labels, silence gaps, and scene boundaries.

Examples:
    uv run python scripts/transcript_view.py --list-chunks
    uv run python scripts/transcript_view.py <clip_id> --chunk 0
    uv run python scripts/transcript_view.py <clip_id> --start 0 --end 400 --raw
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, io_atomic, timecode as TC


def _format_window(words: list[dict], silences: list[dict], scenes: list[dict],
                   start_i: int, end_i: int, show_conf_below: float = 0.6) -> str:
    win = [w for w in words if start_i <= w["i"] <= end_i]
    if not win:
        return "(empty window)"
    sil_starts = [(s["s"], s["d"]) for s in silences]
    sc_starts = [(sc["start_s"], sc["index"]) for sc in scenes]

    lines: list[str] = []
    cur_line: list[str] = []
    cur_spk = None
    last_e = win[0]["s"]
    last_tc_t = -999.0

    def flush():
        if cur_line:
            lines.append(" ".join(cur_line))
            cur_line.clear()

    for w in win:
        # Scene marker
        for st, sidx in sc_starts:
            if last_e < st <= w["s"]:
                flush()
                lines.append(f"--- [SCENE {sidx} @ {TC.hms(st)}] ---")
        # Silence marker
        gap = w["s"] - last_e
        if gap >= 0.6:
            flush()
            lines.append(f"[PAUSE {gap:.1f}s]")
        # Speaker change
        spk = w.get("spk")
        if spk and spk != cur_spk:
            flush()
            lines.append(f"\n[{spk} @ {TC.hms(w['s'])}]")
            cur_spk = spk
            last_tc_t = w["s"]
        elif w["s"] - last_tc_t >= 30.0:
            flush()
            lines.append(f"[{TC.hms(w['s'])}]")
            last_tc_t = w["s"]

        tok = f"{w['i']}:{w['w']}"
        if w.get("conf", 1.0) < show_conf_below:
            tok += f"(?{w['conf']:.2f})"
        cur_line.append(tok)
        if len(cur_line) >= 14 or w["w"].endswith((".", "?", "!")):
            flush()
        last_e = w["e"]
    flush()
    return "\n".join(lines)


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    ecfg = C.stage_cfg(cfg, "edit_plan")
    chunk_w = int(args.chunk_words or ecfg.get("chunk_words", 1500))
    overlap_w = int(args.overlap or ecfg.get("chunk_overlap_words", 150))
    step = max(1, chunk_w - overlap_w)

    clip_ids = [args.clip] if args.clip else [
        cid for cid in D.clips(root) if P.words(cid).exists()
    ]
    if not clip_ids:
        raise cli.Exit(cli.ERROR, summary="no transcripts found in 04_transcripts/")

    if args.list_chunks:
        manifest_chunks = []
        for cid in clip_ids:
            ws = D.words(root, cid, prefer_clean=not args.raw)
            n = len(ws)
            chunks = []
            idx = 0
            pos = 0
            while pos < n:
                end = min(n - 1, pos + chunk_w - 1)
                chunks.append({
                    "chunk": idx, "start_word": pos, "end_word": end,
                    "start_tc": TC.hms(ws[pos]["s"]), "end_tc": TC.hms(ws[end]["e"]),
                })
                if end >= n - 1:
                    break
                pos += step
                idx += 1
            manifest_chunks.append({"clip": cid, "word_count": n, "chunks": chunks})
        if args.json:
            return {"summary": f"{len(manifest_chunks)} transcript(s) chunked", "clips": manifest_chunks}
        for mc in manifest_chunks:
            print(f"{mc['clip']} ({mc['word_count']} words, {len(mc['chunks'])} chunk(s)):")
            for ch in mc["chunks"]:
                print(f"  chunk {ch['chunk']}: words {ch['start_word']}..{ch['end_word']} ({ch['start_tc']} - {ch['end_tc']})")
        return cli.OK

    cid = clip_ids[0]
    ws = D.words(root, cid, prefer_clean=not args.raw)
    if not ws:
        return {"summary": f"{cid} has 0 words", "clip": cid, "text": ""}

    if args.chunk is not None:
        start_i = args.chunk * step
        end_i = min(len(ws) - 1, start_i + chunk_w - 1)
    else:
        start_i = args.start if args.start is not None else 0
        end_i = args.end if args.end is not None else min(len(ws) - 1, start_i + chunk_w - 1)

    sils = (io_atomic.read_json(P.silence(cid), default={}) or {}).get("silences", [])
    scs = (io_atomic.read_json(P.scenes(cid), default={}) or {}).get("scenes", [])
    text = _format_window(ws, sils, scs, start_i, end_i, float(C.get(cfg, "review.min_word_conf", 0.6)))

    if args.json:
        return {
            "summary": f"{cid} words {start_i}..{end_i} of {len(ws) - 1}",
            "clip": cid, "start_word": start_i, "end_word": end_i, "total_words": len(ws), "text": text,
        }
    print(f"=== {cid} | words {start_i}..{end_i} / {len(ws) - 1} ===")
    print(text)
    return cli.OK


if __name__ == "__main__":
    ap = cli.parser(__doc__)
    ap.add_argument("clip", nargs="?", default=None, help="clip id")
    ap.add_argument("--list-chunks", action="store_true", help="list available chunks for all transcripts")
    ap.add_argument("--chunk", type=int, default=None, help="0-based chunk index")
    ap.add_argument("--start", type=int, default=None, help="start word index")
    ap.add_argument("--end", type=int, default=None, help="end word index (inclusive)")
    ap.add_argument("--chunk-words", type=int, default=None)
    ap.add_argument("--overlap", type=int, default=None)
    ap.add_argument("--raw", action="store_true", help="read raw .words.json instead of .clean.json")
    cli.run(main, ap)
