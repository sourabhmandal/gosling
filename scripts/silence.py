"""S3 analyze (2/4): detect silences via ffmpeg silencedetect (analysis only; audio is never modified).

Writes 03_analysis/<clip>.silence.json and flags long silences that may be deliberate pauses.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, io_atomic, log, media, review as R, timecode as TC

_RE_START = re.compile(r"silence_start:\s*([0-9.]+)")
_RE_END = re.compile(r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)")


def _detect_silence(src: Path, db: float, min_s: float) -> list[dict]:
    p = media.run(
        ["ffmpeg", "-nostdin", "-i", str(src), "-af", f"silencedetect=n={db}dB:d={min_s}", "-f", "null", "-"],
        check=False,
    )
    silences: list[dict] = []
    cur_start: float | None = None
    for line in (p.stderr or "").splitlines():
        ms = _RE_START.search(line)
        if ms:
            cur_start = float(ms.group(1))
        me = _RE_END.search(line)
        if me:
            end = float(me.group(1))
            dur = float(me.group(2))
            start = cur_start if cur_start is not None else max(0.0, end - dur)
            silences.append({"s": round(start, 3), "e": round(end, 3), "d": round(dur, 3)})
            cur_start = None
    return silences


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    lg = log.get("silence", root, quiet=args.json)
    cli.require_upstream(root, "analyze", cfg, force=args.force)

    acfg = C.stage_cfg(cfg, "analyze")
    db = float(acfg.get("silence_db", -35))
    min_s = float(acfg.get("min_silence_s", 0.5))
    long_s = float(acfg.get("long_silence_s", 3.0))
    only = cli.only_set(args)

    targets = [c for c in D.clips(root).values()
               if c.get("has_audio") and c.get("role") not in ("music", "still")
               and (not only or c["id"] in only)]

    done, cached, review_added = [], [], 0
    for c in targets:
        cid = c["id"]
        out_path = P.silence(cid)
        if out_path.exists() and not args.force:
            cached.append(cid)
            continue
        if args.dry_run:
            done.append(cid)
            continue

        src = D.media_path(root, c, cfg, for_timeline=False)
        lg.info("detecting silences in %s (%ddB, >=%.2fs)", cid, db, min_s)
        sils = _detect_silence(src, db, min_s)
        io_atomic.write_json(out_path, {
            "clip": cid, "threshold_db": db, "min_silence_s": min_s, "silences": sils,
        })
        # Flag very long silences inside talking_head/tutorial that could be deliberate dramatic pauses
        if C.get(cfg, "brief.video_type") != "cinematic":
            for s in [x for x in sils if x["d"] >= long_s][:8]:
                R.add(root, cfg=cfg, stage="analyze", kind="long_silence", severity="low",
                      clip=cid, time_hint=TC.hms(s["s"]),
                      question=f"{s['d']:.1f}s silence at {TC.hms(s['s'])} in {cid}. Trim dead air or deliberate pause?",
                      options=[
                          {"key": "a", "label": "Trim dead air", "default": True},
                          {"key": "b", "label": "Keep as deliberate pause"},
                      ],
                      evidence=s, dedupe_key=f"longsil:{cid}:{int(s['s'])}")
                review_added += 1
        done.append(cid)

    return {
        "summary": f"silence detection: {len(done)} processed, {len(cached)} cached",
        "processed": done, "cached": cached, "review_added": review_added,
    }


if __name__ == "__main__":
    cli.run(main, cli.parser(__doc__, stage="analyze"))
