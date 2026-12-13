"""S3 analyze (1/4): detect scene boundaries with PySceneDetect.

Writes 03_analysis/<clip>.scenes.json and flags borderline scene boundaries
(within scene_threshold +/- borderline_band) to the review queue.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, io_atomic, log, review as R, timecode as TC


def _detect(video_path: Path, threshold: float, band: float) -> tuple[list[dict], list[dict]]:
    from scenedetect import ContentDetector, SceneManager, open_video

    low_thr = max(5.0, threshold - band)
    video = open_video(str(video_path))
    mgr_main = SceneManager()
    mgr_main.add_detector(ContentDetector(threshold=threshold))
    mgr_low = SceneManager()
    mgr_low.add_detector(ContentDetector(threshold=low_thr))

    # Single pass via stats or two fast passes on 720p proxy
    mgr_main.detect_scenes(video=video)
    main_list = mgr_main.get_scene_list()

    video2 = open_video(str(video_path))
    mgr_low.detect_scenes(video=video2)
    low_list = mgr_low.get_scene_list()

    dur = video.duration.get_seconds()
    if not main_list:
        scenes = [{"index": 0, "start_s": 0.0, "end_s": round(dur, 3), "borderline": False}]
    else:
        scenes = [
            {"index": i, "start_s": round(s.get_seconds(), 3), "end_s": round(e.get_seconds(), 3), "borderline": False}
            for i, (s, e) in enumerate(main_list)
        ]

    # Cuts detected by low_thr that are NOT within 0.5s of a main cut are borderline candidates
    main_cuts = {round(sc["start_s"], 1) for sc in scenes[1:]}
    borderline = []
    for s, _ in low_list[1:]:
        t = round(s.get_seconds(), 3)
        if not any(abs(t - mc) < 0.6 for mc in main_cuts):
            borderline.append({"t_s": t})
            # Mark enclosing scene as having a borderline boundary
            for sc in scenes:
                if sc["start_s"] <= t <= sc["end_s"]:
                    sc["borderline"] = True
                    break
    return scenes, borderline


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    lg = log.get("scenes", root, quiet=args.json)
    cli.require_upstream(root, "analyze", cfg, force=args.force)

    acfg = C.stage_cfg(cfg, "analyze")
    thr = float(args.threshold if args.threshold is not None else acfg.get("scene_threshold", 27.0))
    band = float(acfg.get("borderline_band", 4.0))
    only = cli.only_set(args)

    targets = [c for c in D.clips(root).values()
               if c.get("has_video") and c.get("role") != "still"
               and (not only or c["id"] in only)]

    done, cached, review_added = [], [], 0
    for c in targets:
        cid = c["id"]
        out_path = P.scenes(cid)
        if out_path.exists() and not args.force:
            cached.append(cid)
            continue
        if args.dry_run:
            done.append(cid)
            continue

        src = D.media_path(root, c, cfg, for_timeline=False)
        lg.info("detecting scenes in %s (threshold=%.1f, band=%.1f)", cid, thr, band)
        scenes, borderline = _detect(src, thr, band)
        io_atomic.write_json(out_path, {
            "clip": cid, "fps": c.get("fps"), "threshold": thr,
            "borderline_band": band, "scenes": scenes, "borderline_cuts": borderline,
        })
        for b in borderline[:8]:
            t = b["t_s"]
            R.add(root, cfg=cfg, stage="analyze", kind="borderline_scene", severity="low",
                  clip=cid, time_hint=TC.hms(t),
                  question=f"Borderline scene cut at {TC.hms(t)} in {cid} (near threshold {thr}). Treat as a scene change?",
                  options=[
                      {"key": "a", "label": "Ignore (keep as one scene)", "default": True},
                      {"key": "b", "label": "Split scene here"},
                  ],
                  evidence={"t_s": t, "threshold": thr}, dedupe_key=f"bscene:{cid}:{int(t)}")
            review_added += 1
        done.append(cid)

    return {
        "summary": f"scene detection: {len(done)} processed, {len(cached)} cached",
        "processed": done, "cached": cached, "review_added": review_added,
        "next": "uv run python scripts/silence.py && uv run python scripts/contact_sheet.py",
    }


if __name__ == "__main__":
    ap = cli.parser(__doc__, stage="analyze")
    ap.add_argument("--threshold", type=float, default=None)
    cli.run(main, ap)
