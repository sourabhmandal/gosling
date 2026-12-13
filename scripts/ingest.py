"""S1 ingest: scan 01_raw/**, probe media, infer roles, detect VFR/mixed-fps/multicam/dupes,
build 720p CFR proxies (h264_videotoolbox on Mac), optionally conform VFR to mezzanine.

Originals in 01_raw/ are strictly read-only.
"""
from __future__ import annotations

import fnmatch
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, hashing, io_atomic, log, media, review as R, stage as S
from lib.timecode import fps_label, parse_fps

MEDIA_EXTS = {
    ".mov", ".mp4", ".mxf", ".mkv", ".m4v", ".avi", ".webm",
    ".m4a", ".wav", ".mp3", ".aac", ".flac", ".aif", ".aiff",
    ".png", ".jpg", ".jpeg", ".webp", ".tiff", ".heic",
}
STILL_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".tiff", ".heic"}
AUDIO_EXTS = {".m4a", ".wav", ".mp3", ".aac", ".flac", ".aif", ".aiff"}
FOLDER_ROLES = {
    "a_roll": "a_roll", "aroll": "a_roll",
    "b_roll": "b_roll", "broll": "b_roll",
    "screen": "screen", "screencast": "screen",
    "music": "music", "audio": "music", "sfx": "music",
    "stills": "still", "images": "still",
}


def _infer_role(rel: Path, probe: dict, cfg: dict, clip_id: str) -> tuple[str, str]:
    overrides = cfg.get("role_overrides") or {}
    if clip_id in overrides:
        return overrides[clip_id], "override"
    if str(rel) in overrides:
        return overrides[str(rel)], "override"

    if C.get(cfg, "stages.ingest.roles_from_folders", True):
        for part in rel.parts[:-1]:
            key = part.lower().replace("-", "_")
            if key in FOLDER_ROLES:
                return FOLDER_ROLES[key], "folder"

    ext = rel.suffix.lower()
    if ext in STILL_EXTS or probe.get("is_still"):
        return "still", "guess"
    if ext in AUDIO_EXTS or (probe.get("has_audio") and not probe.get("has_video")):
        return "music", "guess"
    # Video file directly in 01_raw/ with no role folder -> uncertain unless single-clip or clear
    if probe.get("has_video") and not probe.get("has_audio"):
        return "b_roll", "guess"
    return "a_roll", "guess"


def _make_proxy(src: Path, dst: Path, height: int, hwaccel: str, target_fps: str | None) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    enc = "h264_videotoolbox" if (hwaccel == "videotoolbox" and media.IS_MAC and media.has_encoder("h264_videotoolbox")) else "libx264"
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(src)]
    vf = f"scale=-2:'min({height},ih)'"
    cmd += ["-vf", vf]
    if target_fps:
        cmd += ["-r", target_fps]
    cmd += ["-fps_mode", "cfr", "-c:v", enc]
    if enc == "h264_videotoolbox":
        cmd += ["-q:v", "65", "-pix_fmt", "yuv420p"]
    else:
        cmd += ["-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p"]
    cmd += ["-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(dst)]
    media.run(cmd, keep_awake=True)


def _conform_vfr(src: Path, dst: Path, fps: str) -> None:
    """Create CFR ProRes 422 LT mezzanine (audio copied untouched)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    enc = "prores_videotoolbox" if (media.IS_MAC and media.has_encoder("prores_videotoolbox")) else "prores_ks"
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(src),
           "-r", str(fps), "-fps_mode", "cfr", "-c:v", enc, "-profile:v", "1",
           "-c:a", "copy", str(dst)]
    media.run(cmd, keep_awake=True)


def _detect_multicam(clips: list[dict]) -> list[list[str]]:
    """Heuristic: clips with similar duration (within 2s) and creation_time within 60s."""
    by_pair: list[list[str]] = []
    vclips = [c for c in clips if c.get("status") == "ok" and c.get("has_video") and c.get("duration_s", 0) > 10]
    used: set[str] = set()
    for i, a in enumerate(vclips):
        if a["id"] in used:
            continue
        group = [a["id"]]
        for b in vclips[i + 1:]:
            if b["id"] in used:
                continue
            if abs(a["duration_s"] - b["duration_s"]) <= 2.5 and a.get("creation_time") and b.get("creation_time"):
                if a["creation_time"][:16] == b["creation_time"][:16]:
                    group.append(b["id"])
        if len(group) > 1:
            used.update(group)
            by_pair.append(group)
    return by_pair


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    lg = log.get("ingest", root, quiet=args.json)
    only = cli.only_set(args)

    if not P.raw.exists():
        raise cli.Exit(cli.BLOCKED, summary=f"01_raw/ not found at {P.raw}",
                       next="check external drive mount or run scripts/init_project.py")

    # Detect unmounted symlinked raw directory
    if P.raw.is_symlink() and not P.raw.resolve().exists():
        raise cli.Exit(cli.BLOCKED, summary=f"01_raw/ target drive appears unmounted ({P.raw.readlink()})",
                       next="reconnect the external drive and retry ingest")

    icfg = C.stage_cfg(cfg, "ingest")
    ign = icfg.get("ignore", [".DS_Store", "._*"])
    existing = io_atomic.read_json(P.manifest, default={"clips": []})
    prev_by_rel = {c.get("rel_path"): c for c in existing.get("clips", [])}

    files: list[Path] = []
    for p in sorted(P.raw.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(P.raw)
        if "_support" in rel.parts:
            continue
        if any(fnmatch.fnmatch(p.name, g) for g in ign):
            continue
        if p.suffix.lower() not in MEDIA_EXTS:
            continue
        files.append(p)

    if not files:
        raise cli.Exit(cli.BLOCKED, summary="no media files found in 01_raw/",
                       next="drop raw footage into 01_raw/ (optionally in a_roll/, b_roll/, screen/, music/)")

    clips: list[dict[str, Any]] = []
    seen_hashes: dict[str, str] = {}
    review_added = 0
    warnings: list[str] = []
    outputs: list[Path] = [P.manifest]

    for p in files:
        rel_str = str(p.relative_to(root))
        rel_raw = p.relative_to(P.raw)
        size = p.stat().st_size
        prev = prev_by_rel.get(rel_str)
        cid = prev["id"] if (prev and prev.get("size") == size and not args.force) else hashing.clip_id(p)

        if only and cid not in only and p.stem not in only and p.name not in only:
            if prev:
                clips.append(prev)
            continue

        chash = prev["hash"] if (prev and prev.get("size") == size and not args.force) else hashing.quick_hash(p, 12)
        if chash in seen_hashes:
            warnings.append(f"duplicate file: {rel_str} has same hash as {seen_hashes[chash]}")
            if not args.dry_run:
                R.add(root, cfg=cfg, stage="ingest", kind="duplicate_file", severity="low", clip=cid,
                      question=f"'{rel_str}' is an exact duplicate of '{seen_hashes[chash]}'. Keep or ignore?",
                      options=[
                          {"key": "a", "label": "Ignore duplicate", "default": True},
                          {"key": "b", "label": "Keep both"},
                      ],
                      evidence={"duplicate_of": seen_hashes[chash], "path": rel_str},
                      dedupe_key=f"dup:{chash}")
                review_added += 1
        else:
            seen_hashes[chash] = rel_str

        # Probe
        try:
            pr = media.probe_summary(p)
        except Exception as e:
            lg.error("corrupt or unreadable file %s: %s", rel_str, e)
            clips.append({
                "id": cid, "path": str(p.resolve()), "rel_path": rel_str,
                "role": "unknown", "role_source": "guess", "status": "error",
                "error": str(e)[:400], "hash": chash, "size": size,
            })
            if not args.dry_run:
                R.add(root, cfg=cfg, stage="ingest", kind="corrupt_file", severity="medium", clip=cid,
                      question=f"'{rel_str}' could not be read by ffprobe. Skip it?",
                      options=[{"key": "a", "label": "Skip corrupt file", "default": True}],
                      evidence={"error": str(e)[:300]}, dedupe_key=f"corrupt:{cid}")
                review_added += 1
            continue

        if not pr.get("is_still") and pr.get("duration_s", 0) <= 0.01:
            lg.warning("zero-duration file %s", rel_str)
            clips.append({
                "id": cid, "path": str(p.resolve()), "rel_path": rel_str,
                "role": "unknown", "role_source": "guess", "status": "error",
                "error": "zero duration", "hash": chash, "size": size,
            })
            if not args.dry_run:
                R.add(root, cfg=cfg, stage="ingest", kind="zero_duration", severity="medium", clip=cid,
                      question=f"'{rel_str}' has 0s duration. Skip it?",
                      options=[{"key": "a", "label": "Skip", "default": True}],
                      dedupe_key=f"zerodur:{cid}")
                review_added += 1
            continue

        role, role_src = _infer_role(rel_raw, pr, cfg, cid)
        # Flag audio-less clip inside a_roll/ (looks like an interview missing audio)
        if role == "a_roll" and pr.get("has_video") and not pr.get("has_audio"):
            if not args.dry_run:
                R.add(root, cfg=cfg, stage="ingest", kind="audioless_aroll", severity="medium", clip=cid,
                      question=f"'{rel_str}' is marked A-roll but has no audio stream. Reclassify as B-roll or keep?",
                      options=[
                          {"key": "a", "label": "Treat as B-roll", "default": True},
                          {"key": "b", "label": "Keep as A-roll (external audio synced later)"},
                      ],
                      dedupe_key=f"noaudio:{cid}")
                review_added += 1

        entry: dict[str, Any] = {
            "id": cid,
            "path": str(p.resolve()),
            "rel_path": rel_str,
            "role": role,
            "role_source": role_src,
            "status": "ok",
            "hash": chash,
            "size": size,
            "duration_s": round(pr["duration_s"], 4),
            "fps": pr.get("fps"),
            "fps_float": pr.get("fps_float"),
            "vfr": bool(pr.get("vfr", False)),
            "nb_frames": pr.get("nb_frames"),
            "width": pr.get("width"),
            "height": pr.get("height"),
            "rotation": pr.get("rotation", 0),
            "codec": pr.get("codec"),
            "has_video": pr["has_video"],
            "has_audio": pr["has_audio"],
            "audio_channels": pr["audio_channels"],
            "timecode": pr.get("timecode"),
            "creation_time": pr.get("creation_time"),
            "proxy": None,
            "mezzanine": None,
        }

        # Build 720p CFR proxy for video clips
        if pr["has_video"] and not pr.get("is_still") and icfg.get("make_proxies", True):
            proxy_path = P.proxy(cid)
            if not args.dry_run and (args.force or not proxy_path.exists()):
                lg.info("building proxy for %s (%s)", cid, p.name)
                _make_proxy(p, proxy_path, int(icfg.get("proxy_height", 720)),
                            icfg.get("hwaccel", "videotoolbox"), pr.get("fps"))
            entry["proxy"] = str(proxy_path.relative_to(root))
            outputs.append(proxy_path)

        # Optional VFR conform to mezzanine
        if entry["vfr"] and icfg.get("conform_vfr") is True:
            target_fps = str(C.get(cfg, "output.fps", 30))
            mezz_path = P.mezzanine / f"{cid}.mov"
            if not args.dry_run and (args.force or not mezz_path.exists()):
                lg.info("conforming VFR clip %s -> %s fps ProRes", cid, target_fps)
                _conform_vfr(p, mezz_path, target_fps)
            entry["mezzanine"] = str(mezz_path.relative_to(root))
            outputs.append(mezz_path)

        clips.append(entry)

    # Apply confirmed multicam groups from config
    mc_cfg = icfg.get("multicam_groups") or {}
    for gname, members in mc_cfg.items():
        for c in clips:
            if c["id"] in members:
                c["multicam_group"] = gname

    # Compute manifest facts for preflight questions
    ok_clips = [c for c in clips if c.get("status") == "ok"]
    fps_vals = sorted({fps_label(c["fps"]) for c in ok_clips if c.get("fps") and c.get("has_video")})
    vfr_clips = [c["id"] for c in ok_clips if c.get("vfr")]
    # Role is uncertain if multiple video clips sit outside role folders and weren't overridden
    guessed_videos = [c["id"] for c in ok_clips if c.get("has_video") and c.get("role_source") == "guess"]
    uncertain_roles = guessed_videos if len(guessed_videos) > 1 else []
    mc_cands = _detect_multicam(ok_clips)
    mc_unconfirmed = mc_cands if (mc_cands and icfg.get("multicam_groups") is None) else []
    speech_clips = sum(1 for c in ok_clips if c.get("has_audio") and c.get("role") in ("a_roll", "screen"))

    facts = {
        "clip_count": len(ok_clips),
        "error_count": sum(1 for c in clips if c.get("status") == "error"),
        "fps_values": fps_vals,
        "mixed_fps": len(fps_vals) > 1,
        "vfr_clips": vfr_clips,
        "uncertain_roles": uncertain_roles,
        "multicam_candidates": mc_cands,
        "multicam_unconfirmed": mc_unconfirmed,
        "speech_clips": speech_clips,
        "has_broll": any(c.get("role") == "b_roll" for c in ok_clips),
        "has_music": any(c.get("role") == "music" for c in ok_clips),
    }

    # Auto-set output.fps when single fps or majority_aroll policy
    if not args.dry_run:
        if len(fps_vals) == 1 and C.get(cfg, "output.fps_policy") == "ask_if_mixed":
            f = parse_fps(fps_vals[0])
            C.set_(cfg, "output.fps", int(f) if f.denominator == 1 else f"{f.numerator}/{f.denominator}")
            C.save_project(root, cfg)
        elif C.get(cfg, "output.fps_policy") == "majority_aroll":
            aroll_fps = [c["fps"] for c in ok_clips if c.get("role") == "a_roll" and c.get("fps")]
            if aroll_fps:
                top = Counter(aroll_fps).most_common(1)[0][0]
                f = parse_fps(top)
                C.set_(cfg, "output.fps", int(f) if f.denominator == 1 else f"{f.numerator}/{f.denominator}")
                C.save_project(root, cfg)

        manifest_data = {
            "schema_version": 1,
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "clips": clips,
            "facts": facts,
        }
        io_atomic.write_json(P.manifest, manifest_data)
        S.finish(root, "ingest", outputs=outputs, extra={"clip_count": len(ok_clips)})

    return {
        "summary": f"ingested {len(ok_clips)} clip(s) ({facts['error_count']} error(s), fps: {', '.join(fps_vals) or 'n/a'})",
        "clips": [{"id": c["id"], "role": c["role"], "duration_s": c.get("duration_s"), "fps": c.get("fps_float"), "vfr": c.get("vfr"), "status": c["status"]} for c in clips],
        "facts": facts,
        "review_added": review_added,
        "warnings": warnings,
        "next": "uv run python scripts/preflight.py ingest --json" if (facts["mixed_fps"] or vfr_clips or uncertain_roles) else "uv run python scripts/preflight.py transcribe --json",
    }


if __name__ == "__main__":
    cli.run(main, cli.parser(__doc__, stage="ingest"))
