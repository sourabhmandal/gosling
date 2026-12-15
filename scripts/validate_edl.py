"""S6 edit-plan validator: validate 05_edl/edl.json, snap times to the frame grid, add handles,
reject bad clip IDs / out-of-range word indexes / overlaps, check duration tolerance,
back up previous EDLs to 05_edl/history/, and write 05_edl/edl.resolved.json.

The LLM never computes frame math — this script does.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, io_atomic, review as R, schemas, stage as S, timecode as TC


def _max_frames(clip_info: dict, fps) -> int:
    """Clip length in timeline-rate frames (uses nb_frames only when clip fps matches timeline fps)."""
    dur_clip = float(clip_info.get("duration_s") or 0.0)
    clip_fps = clip_info.get("fps_float")
    if clip_info.get("nb_frames") and clip_fps and abs(float(clip_fps) - float(fps)) < 0.05:
        return int(clip_info["nb_frames"])
    return max(1, TC.s2f(dur_clip, fps))


def _snap_cut(cut: schemas.Cut, clip_info: dict, words: list[dict] | None, scenes: list[dict] | None,
              fps, handle_f: int, errors: list[str], warnings: list[str], idx: int) -> dict | None:
    dur_clip = float(clip_info.get("duration_s") or 0.0)
    max_f = _max_frames(clip_info, fps)
    handle_s = TC.f2s(handle_f, fps)

    if cut.in_word is not None and cut.out_word is not None:
        if words is None:
            errors.append(f"cuts[{idx}] ({cut.clip}): no transcript found for word-indexed cut")
            return None
        i, o = cut.in_word, cut.out_word
        if i > o:
            errors.append(f"cuts[{idx}] ({cut.clip}): in_word {i} > out_word {o}")
            return None
        if o >= len(words):
            errors.append(f"cuts[{idx}] ({cut.clip}): out_word {o} >= word count {len(words)}")
            return None
        # Never swallow neighbor words
        lo = (words[i - 1]["e"] + words[i]["s"]) / 2.0 if i > 0 else 0.0
        hi = (words[o]["e"] + words[o + 1]["s"]) / 2.0 if o + 1 < len(words) else dur_clip
        start_s = max(words[i]["s"] - handle_s, lo)
        end_s = min(words[o]["e"] + handle_s, hi)
        sf = max(0, TC.s2f(start_s, fps))
        ef = min(max_f, TC.s2f(end_s, fps))
        text = " ".join(w["w"] for w in words[i:o + 1])
        # Mid-phrase heuristic warning
        if o + 1 < len(words) and (words[o + 1]["s"] - words[o]["e"]) < 0.08 and not words[o]["w"].endswith((".", "?", "!", ",", ";", ":")):
            warnings.append(f"cuts[{idx}] ({cut.id or idx}) may end mid-phrase at word {o} ('{words[o]['w']}')")
    else:
        if not scenes:
            errors.append(f"cuts[{idx}] ({cut.clip}): no scenes.json found for scene-indexed cut")
            return None
        sc_map = {s["index"]: s for s in scenes}
        lo_sc = cut.scene if cut.scene is not None else cut.scenes[0]
        hi_sc = cut.scene if cut.scene is not None else cut.scenes[1]
        if lo_sc > hi_sc or lo_sc not in sc_map or hi_sc not in sc_map:
            errors.append(f"cuts[{idx}] ({cut.clip}): invalid scene range {lo_sc}..{hi_sc}")
            return None
        sf = max(0, TC.s2f(sc_map[lo_sc]["start_s"], fps))
        ef = min(max_f, TC.s2f(sc_map[hi_sc]["end_s"], fps))
        text = f"[scene {lo_sc}..{hi_sc}]"

    if ef - sf < 2:
        errors.append(f"cuts[{idx}] ({cut.clip}): resolved duration is only {ef - sf} frame(s)")
        return None

    return {
        "id": cut.id or f"c{idx + 1:03d}",
        "idx": idx,
        "clip": cut.clip,
        "angle": cut.angle,
        "in_word": cut.in_word,
        "out_word": cut.out_word,
        "scene": cut.scene,
        "scenes": list(cut.scenes) if cut.scenes else None,
        "role": cut.role,
        "src_in_f": sf,
        "dur_f": ef - sf,
        "speed": cut.speed,
        "note": cut.note,
        "review": cut.review,
        "locked": cut.locked,
        "text": text,
    }


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    edl_path = Path(args.edl) if args.edl else P.edl
    if not edl_path.exists():
        raise cli.Exit(cli.ERROR, summary=f"EDL not found: {edl_path}")

    raw = io_atomic.read_json(edl_path)
    try:
        edl = schemas.EDL.model_validate(raw)
    except ValidationError as e:
        raise cli.Exit(cli.ERROR, summary="EDL schema validation failed", errors=schemas.format_errors(e))

    fps = TC.parse_fps(C.get(cfg, "output.fps", 30))
    handle_f = int(C.get(cfg, "stages.edit_plan.handle_frames", 3))
    clips_map = D.clips(root)
    errors: list[str] = []
    warnings: list[str] = []
    review_added = 0

    # Assign stable IDs if --fix
    if args.fix:
        for i, c in enumerate(edl.cuts):
            if not c.id:
                c.id = f"c{i + 1:03d}"
        for i, b in enumerate(edl.broll):
            if not b.id:
                b.id = f"b{i + 1:03d}"
        for i, ch in enumerate(edl.chapters):
            if not ch.id:
                ch.id = f"ch{i + 1:02d}"
        for i, m in enumerate(edl.markers):
            if not m.id:
                m.id = f"m{i + 1:03d}"

    words_cache: dict[str, list[dict] | None] = {}
    scenes_cache: dict[str, list[dict] | None] = {}

    def get_words(cid: str):
        if cid not in words_cache:
            words_cache[cid] = D.words(root, cid, prefer_clean=True) if P.words(cid).exists() else None
        return words_cache[cid]

    def get_scenes(cid: str):
        if cid not in scenes_cache:
            sc = io_atomic.read_json(P.scenes(cid)) if P.scenes(cid).exists() else None
            scenes_cache[cid] = sc.get("scenes", []) if sc else None
        return scenes_cache[cid]

    # 1. Resolve cuts
    resolved_cuts: list[dict[str, Any]] = []
    tl_f = 0
    for idx, c in enumerate(edl.cuts):
        if c.clip not in clips_map:
            errors.append(f"cuts[{idx}]: unknown clip id '{c.clip}'")
            continue
        if c.angle and c.angle not in clips_map:
            errors.append(f"cuts[{idx}]: unknown multicam angle clip id '{c.angle}'")
            continue
        rc = _snap_cut(c, clips_map[c.clip], get_words(c.clip), get_scenes(c.clip), fps, handle_f, errors, warnings, idx)
        if rc is None:
            continue
        rc["tl_start_f"] = tl_f
        tl_f += rc["dur_f"]
        resolved_cuts.append(rc)

    # Check overlapping word ranges in same source (hook reuse is allowed as a warning)
    by_clip: dict[str, list[dict]] = {}
    for rc in resolved_cuts:
        if rc["in_word"] is not None:
            by_clip.setdefault(rc["clip"], []).append(rc)
    for cid, cs in by_clip.items():
        cs_sorted = sorted(cs, key=lambda x: x["in_word"])
        for p, q in zip(cs_sorted, cs_sorted[1:]):
            if q["in_word"] <= p["out_word"]:
                if "hook" in (p["role"], q["role"]):
                    warnings.append(f"hook cut {p['id']}/{q['id']} reuses words from body in {cid} (intentional teaser)")
                else:
                    errors.append(f"cuts {p['id']} and {q['id']} overlap in {cid} (words {p['in_word']}-{p['out_word']} vs {q['in_word']}-{q['out_word']})")

    def word_to_tl(ref: schemas.WordRef, what: str) -> int | None:
        ws = get_words(ref.clip)
        if ws is None:
            errors.append(f"{what}: unknown or untranscribed clip '{ref.clip}'")
            return None
        if ref.word >= len(ws):
            errors.append(f"{what}: word {ref.word} >= word count {len(ws)} in {ref.clip}")
            return None
        for rc in resolved_cuts:
            if rc["clip"] == ref.clip and rc["in_word"] is not None and rc["in_word"] <= ref.word <= rc["out_word"]:
                off = max(0, TC.s2f(ws[ref.word]["s"], fps) - rc["src_in_f"])
                return rc["tl_start_f"] + min(off, rc["dur_f"] - 1)
        errors.append(f"{what}: word {ref.word} of {ref.clip} is not inside any kept cut")
        return None

    # 2. Resolve B-roll
    resolved_broll: list[dict[str, Any]] = []
    for i, b in enumerate(edl.broll):
        if b.clip not in clips_map:
            errors.append(f"broll[{i}]: unknown clip id '{b.clip}'")
            continue
        t = word_to_tl(b.at, f"broll[{i}]")
        if t is None:
            continue
        binfo = clips_map[b.clip]
        max_bf = _max_frames(binfo, fps)
        src_in_s = b.src_in_s or 0.0
        if b.scene is not None:
            scs = get_scenes(b.clip) or []
            sc_map = {s["index"]: s for s in scs}
            if b.scene not in sc_map:
                errors.append(f"broll[{i}]: scene {b.scene} not found in {b.clip}")
                continue
            src_in_s = sc_map[b.scene]["start_s"]
        in_f = TC.s2f(src_in_s, fps)
        dur_f = TC.s2f(b.dur_s, fps)
        if in_f + dur_f > max_bf:
            if args.fix and max_bf - in_f >= int(float(fps) * 0.5):
                dur_f = max_bf - in_f
                warnings.append(f"broll[{i}] trimmed to clip end ({TC.f2s(dur_f, fps):.2f}s)")
            else:
                errors.append(f"broll[{i}]: {b.clip} too short for in={in_f} + dur={dur_f} > {max_bf} frames")
                continue
        if t + dur_f > tl_f:
            dur_f = max(1, tl_f - t)
            warnings.append(f"broll[{i}] trimmed at timeline end")
        resolved_broll.append({
            "id": b.id or f"b{i + 1:03d}", "clip": b.clip,
            "tl_start_f": t, "src_in_f": in_f, "dur_f": dur_f,
            "reason": b.reason, "review": b.review,
        })
    resolved_broll.sort(key=lambda x: x["tl_start_f"])
    for p, q in zip(resolved_broll, resolved_broll[1:]):
        if q["tl_start_f"] < p["tl_start_f"] + p["dur_f"]:
            if args.fix:
                p["dur_f"] = max(1, q["tl_start_f"] - p["tl_start_f"])
                warnings.append(f"trimmed overlapping broll {p['id']} before {q['id']}")
            else:
                errors.append(f"broll overlap: {p['id']} and {q['id']} at frame {q['tl_start_f']}")

    # 3. Chapters & markers
    resolved_chapters = []
    for i, ch in enumerate(edl.chapters):
        t = word_to_tl(ch.at, f"chapters[{i}]")
        if t is not None:
            resolved_chapters.append({"id": ch.id or f"ch{i + 1:02d}", "title": ch.title, "tl_f": t})
    resolved_markers = []
    for i, m in enumerate(edl.markers):
        t = word_to_tl(m.at, f"markers[{i}]")
        if t is not None:
            resolved_markers.append({
                "id": m.id or f"m{i + 1:03d}", "kind": m.kind, "tl_f": t,
                "dur_f": TC.s2f(m.dur_s, fps) if m.dur_s else 1, "note": m.note,
            })

    # 4. Music tracks (placed untouched, no processing)
    resolved_music = []
    for i, mu in enumerate(edl.music):
        if mu.clip not in clips_map:
            errors.append(f"music[{i}]: unknown clip id '{mu.clip}'")
            continue
        t = word_to_tl(mu.at, f"music[{i}]") if mu.at else 0
        if t is None:
            continue
        minfo = clips_map[mu.clip]
        clip_dur_f = TC.s2f(minfo.get("duration_s", 0), fps)
        in_f = TC.s2f(mu.src_in_s, fps)
        dur_f = TC.s2f(mu.dur_s, fps) if mu.dur_s else min(clip_dur_f - in_f, max(1, tl_f - t))
        resolved_music.append({
            "id": mu.id or f"mu{i + 1:02d}", "clip": mu.clip,
            "tl_start_f": t, "src_in_f": in_f, "dur_f": max(1, dur_f), "note": mu.note,
        })

    if errors:
        raise cli.Exit(cli.ERROR, summary=f"EDL validation failed ({len(errors)} error(s))",
                       errors=errors, warnings=warnings)

    # 5. Duration tolerance check against brief.target_minutes
    total_s = TC.f2s(tl_f, fps)
    target_min = C.get(cfg, "brief.target_minutes")
    tol_pct = float(C.get(cfg, "review.duration_tolerance_pct", 15))
    if target_min and float(target_min) > 0:
        target_s = float(target_min) * 60.0
        diff_pct = ((total_s - target_s) / target_s) * 100.0
        if abs(diff_pct) > tol_pct:
            direction = "over" if diff_pct > 0 else "under"
            warnings.append(f"total duration {total_s/60:.2f} min is {abs(diff_pct):.1f}% {direction} target ({target_min} min)")
            if not args.dry_run:
                R.add(root, cfg=cfg, stage="edit_plan", kind="duration_tolerance", severity="medium",
                      question=f"Rough cut is {total_s/60:.1f} min vs {target_min} min target ({abs(diff_pct):.0f}% {direction}). Accept or tighten?",
                      options=[
                          {"key": "a", "label": f"Accept {total_s/60:.1f} min as-is", "default": True},
                          {"key": "b", "label": f"Revise EDL closer to {target_min} min"},
                      ],
                      evidence={"actual_s": round(total_s, 1), "target_s": target_s, "diff_pct": round(diff_pct, 1)},
                      dedupe_key="edl:duration_tolerance")
                review_added += 1

    # Verify all referenced review IDs exist in queue
    q_ids = {it.id for it in R.load(root).items}
    for rc in resolved_cuts:
        if rc.get("review") and rc["review"] not in q_ids:
            warnings.append(f"cut {rc['id']} references review '{rc['review']}' which is not yet in queue.json")

    resolved = {
        "schema_version": 1,
        "title": edl.title or cfg.get("name", "main"),
        "fps": f"{fps.numerator}/{fps.denominator}",
        "fps_float": round(float(fps), 4),
        "total_f": tl_f,
        "total_s": round(total_s, 3),
        "total_tc": TC.tc(tl_f, fps),
        "cuts": resolved_cuts,
        "broll": resolved_broll,
        "chapters": resolved_chapters,
        "markers": resolved_markers,
        "music": resolved_music,
    }

    if not args.dry_run:
        io_atomic.backup(edl_path, P.history)
        if args.fix:
            io_atomic.write_json(edl_path, edl.model_dump(mode="json", exclude_none=True))
        io_atomic.write_json(P.edl_resolved, resolved)
        S.finish(root, "edit_plan", outputs=[edl_path, P.edl_resolved],
                 extra={"cuts": len(resolved_cuts), "total_s": round(total_s, 2)})

    rev = R.counts(root)
    return {
        "summary": f"EDL valid: {len(resolved_cuts)} cut(s), {len(resolved_broll)} b-roll, {len(resolved_chapters)} chapter(s), {total_s:.1f}s ({TC.hms(total_s)})",
        "total_s": round(total_s, 2),
        "total_f": tl_f,
        "cuts": len(resolved_cuts),
        "broll": len(resolved_broll),
        "chapters": len(resolved_chapters),
        "review_added": review_added,
        "review_pending": rev["pending"],
        "warnings": warnings,
        "next": "uv run python scripts/review.py present" if rev["pending"] else "uv run python scripts/review.py apply",
    }


if __name__ == "__main__":
    ap = cli.parser(__doc__, stage="edit_plan")
    ap.add_argument("--edl", default=None, help="path to edl.json (default: 05_edl/edl.json)")
    ap.add_argument("--fix", action="store_true", help="assign missing IDs and trim minor b-roll overlaps")
    cli.run(main, ap)
