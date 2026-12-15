"""S10 timeline-build: build OpenTimelineIO + FCPXML + CMX3600 markers EDL + remapped SRT.

Layout:
  V1  A-roll (originals, or conformed mezzanine if VFR-conformed)
  V2  B-roll
  V3  Graphics (rendered HyperFrames overlays)
  A1  A-roll Dialogue (untouched original audio — zero processing)
  A2  Music (untouched original audio — zero processing)
  +   06_timeline/subtitles.srt (re-timed to the edited cut timeline)
  +   06_timeline/markers.edl (chapters + markers)
  +   06_timeline/timeline_report.json

Pre-flight gates:
  1. No pending high-severity review items in queue.json
  2. All planned graphics rendered (if 05_edl/graphics.json has items)
  3. All referenced source media files exist on disk
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

import opentimelineio as otio
from opentimelineio.opentime import RationalTime, TimeRange

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, io_atomic, log, review as R, timecode as TC


def _rt(frames: int, rate: float) -> RationalTime:
    return RationalTime(float(frames), rate)


def _tr(start_f: int, dur_f: int, rate: float) -> TimeRange:
    return TimeRange(_rt(start_f, rate), _rt(dur_f, rate))


def _ext_ref(path: Path, avail_frames: int, rate: float, start_f: int = 0) -> otio.schema.ExternalReference:
    resolved = path.resolve()
    # DaVinci Resolve's OTIO importer expects plain POSIX paths (not percent-encoded file:// URIs)
    # when directories or filenames contain spaces.
    ref = otio.schema.ExternalReference(
        target_url=str(resolved),
        available_range=_tr(start_f, max(1, avail_frames), rate),
    )
    ref.name = resolved.name
    return ref


def _tc_start_f(ci: dict, path: Path, rate: float) -> int:
    """Return embedded source start timecode in timeline-rate frames (0 if none or mezzanine)."""
    tc_str = ci.get("timecode")
    if not tc_str:
        return 0
    orig = ci.get("path")
    if orig and path.resolve() != Path(orig).resolve():
        return 0
    try:
        return int(round(otio.opentime.from_timecode(str(tc_str), rate).value))
    except Exception:
        return 0


def _write_markers_edl(markers: list[dict], fps, start_hours: int, title: str, dst: Path) -> None:
    lines = [f"TITLE: {title} MARKERS", "FCM: NON-DROP FRAME", ""]
    color_map = {
        "chapter": "ResolveColorBlue",
        "punch_in": "ResolveColorGreen",
        "zoom": "ResolveColorCyan",
        "retime": "ResolveColorYellow",
        "beat": "ResolveColorPurple",
        "camera_switch": "ResolveColorMint",
        "review": "ResolveColorRed",
        "note": "ResolveColorCream",
        "todo": "ResolveColorPink",
    }
    for idx, m in enumerate(markers, 1):
        t0 = TC.tc(m["tl_f"], fps, start_hours)
        t1 = TC.tc(m["tl_f"] + max(1, m.get("dur_f", 1)), fps, start_hours)
        col = color_map.get(m.get("kind", "note"), "ResolveColorBlue")
        label = (m.get("title") or m.get("note") or m.get("kind", "marker")).replace("\n", " ")[:120]
        lines.append(f"{idx:03d}  001      V     C        {t0} {t1} {t0} {t1}")
        lines.append(f" |C:{col} |M:{label} |D:{max(1, m.get('dur_f', 1))}")
        lines.append("")
    io_atomic.write_text(dst, "\n".join(lines))


def _write_timeline_srt(root: Path, edl_res: dict, fps, dst: Path, max_chars: int = 38, max_lines: int = 2) -> int:
    """Re-time clean transcript words onto the edited timeline and emit a Resolve-ready SRT."""
    P = C.Paths(root)
    tl_words: list[dict] = []
    words_cache: dict[str, list[dict]] = {}

    for c in edl_res.get("cuts", []):
        if c.get("in_word") is None or c.get("out_word") is None:
            continue
        cid = c["clip"]
        if cid not in words_cache:
            if not P.words(cid).exists():
                continue
            words_cache[cid] = D.words(root, cid, prefer_clean=True)
        ws = words_cache[cid]
        cut_tl_s = TC.f2s(c["tl_start_f"], fps)
        cut_src_s = TC.f2s(c["src_in_f"], fps)
        cut_dur_s = TC.f2s(c["dur_f"], fps)
        for w in ws[c["in_word"]:c["out_word"] + 1]:
            s = cut_tl_s + max(0.0, w["s"] - cut_src_s)
            e = cut_tl_s + min(cut_dur_s, max(0.05, w["e"] - cut_src_s))
            if e > s:
                tl_words.append({"w": w["w"], "s": s, "e": e, "spk": w.get("spk")})

    if not tl_words:
        return 0

    cap = max_chars * max_lines
    blocks: list[str] = []
    buf: list[dict] = []
    buf_len = 0

    def flush():
        nonlocal buf, buf_len
        if not buf:
            return
        t0, t1 = TC.srt_time(buf[0]["s"]), TC.srt_time(max(buf[0]["s"] + 0.1, buf[-1]["e"]))
        txt = " ".join(x["w"] for x in buf)
        if len(txt) > max_chars and max_lines > 1:
            mid = len(txt) // 2
            sp = txt.rfind(" ", 0, mid + 8)
            if sp > 0:
                txt = txt[:sp] + "\n" + txt[sp + 1:]
        blocks.append(f"{len(blocks) + 1}\n{t0} --> {t1}\n{txt}\n")
        buf, buf_len = [], 0

    for w in tl_words:
        wlen = len(w["w"]) + (1 if buf else 0)
        gap = (w["s"] - buf[-1]["e"]) if buf else 0.0
        if buf and (buf_len + wlen > cap or gap > 0.7 or w.get("spk") != buf[-1].get("spk")):
            flush()
        buf.append(w)
        buf_len += len(w["w"]) + (1 if len(buf) > 1 else 0)
        if w["w"].endswith((".", "?", "!")) and len(buf) >= 4:
            flush()
    flush()
    io_atomic.write_text(dst, "\n".join(blocks))
    return len(blocks)


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    lg = log.get("timeline_build", root, quiet=args.json)

    # Gate 1: no pending high-severity review items
    rev = R.counts(root)
    if rev["pending_high"] > 0 and not args.force:
        raise cli.Exit(
            cli.BLOCKED,
            summary=f"cannot build timeline with {rev['pending_high']} pending high-severity review item(s)",
            next="uv run python scripts/review.py present --severity high",
        )
    warnings: list[str] = []
    if rev["deferred"] > 0:
        warnings.append(f"{rev['deferred']} deferred review item(s) remain open (run `review.py present --include-deferred` to inspect)")

    if not P.edl_resolved.exists():
        raise cli.Exit(cli.BLOCKED, summary="05_edl/edl.resolved.json missing; run validate_edl.py first")

    edl_res = io_atomic.read_json(P.edl_resolved)
    fps = TC.parse_fps(edl_res["fps"])
    rate = float(fps)
    tl_cfg = C.stage_cfg(cfg, "timeline")
    start_h = int(tl_cfg.get("start_tc_hours", 1))
    tl_name = args.name or tl_cfg.get("name") or edl_res.get("title") or cfg.get("name", "main")
    clips_map = D.clips(root)

    # Gate 2: graphics rendered if planned
    gfx_items: list[dict] = []
    if P.graphics.exists():
        gplan = io_atomic.read_json(P.graphics) or {}
        planned_ids = [x.get("id") for x in gplan.get("items", [])]
        if planned_ids:
            gidx_path = P.graphics_out / "index.json"
            if not gidx_path.exists():
                raise cli.Exit(cli.BLOCKED, summary="graphics.json has items but 07_exports/graphics/index.json is missing",
                               next="uv run python scripts/render_graphics.py")
            gidx = io_atomic.read_json(gidx_path) or {}
            gfx_items = gidx.get("items", [])
            rendered_ids = {x["id"] for x in gfx_items if Path(x["path"]).exists()}
            missing_gfx = [gid for gid in planned_ids if gid and gid not in rendered_ids]
            if missing_gfx and not args.force:
                raise cli.Exit(cli.BLOCKED, summary=f"{len(missing_gfx)} graphic(s) not rendered: {', '.join(missing_gfx)}",
                               next=f"uv run python scripts/render_graphics.py --only {','.join(missing_gfx)}")

    # Gate 3: all referenced source media exist
    needed_cids = {c["clip"] for c in edl_res.get("cuts", [])}
    needed_cids |= {c["angle"] for c in edl_res.get("cuts", []) if c.get("angle")}
    needed_cids |= {b["clip"] for b in edl_res.get("broll", [])}
    needed_cids |= {m["clip"] for m in edl_res.get("music", [])}
    missing_paths = []
    for cid in sorted(needed_cids):
        if cid not in clips_map:
            missing_paths.append(f"{cid} (not in manifest)")
            continue
        p = D.media_path(root, clips_map[cid], cfg, for_timeline=True)
        if not p.exists():
            missing_paths.append(f"{cid}: {p}")
    if missing_paths:
        mdoc = D.manifest(root)
        mdoc.setdefault("facts", {})["missing_paths_count"] = len(missing_paths)
        if not args.dry_run:
            io_atomic.write_json(P.manifest, mdoc)
        raise cli.Exit(cli.BLOCKED, summary=f"{len(missing_paths)} source file(s) missing on disk",
                       problems=missing_paths,
                       next="reconnect external drive or run: uv run python scripts/relink_media.py --search /Volumes/...")

    # Check fps mismatches against timeline fps
    fps_mismatches = []
    for cid in sorted(needed_cids):
        ci = clips_map[cid]
        if ci.get("has_video") and ci.get("fps_float") and abs(float(ci["fps_float"]) - rate) > 0.05:
            fps_mismatches.append({"clip": cid, "clip_fps": ci["fps_float"], "timeline_fps": round(rate, 3)})
    if fps_mismatches:
        warnings.append(f"{len(fps_mismatches)} clip(s) have fps different from timeline ({TC.fps_label(fps)})")

    if args.dry_run:
        return {"summary": f"dry-run: would build timeline '{tl_name}' ({len(edl_res['cuts'])} cuts, {len(gfx_items)} graphics)"}

    # --- Build OTIO timeline ---
    tl = otio.schema.Timeline(
        name=tl_name,
        global_start_time=_rt(round(3600 * rate * start_h), rate),
        metadata={"Resolve_OTIO": {"Resolve OTIO Meta Version": "1.0"}},
    )
    TK = otio.schema.TrackKind
    v1 = otio.schema.Track(name="V1 A-roll", kind=TK.Video)
    v2 = otio.schema.Track(name="V2 B-roll", kind=TK.Video)
    v3 = otio.schema.Track(name="V3 Graphics", kind=TK.Video)
    a1 = otio.schema.Track(name="A1 Dialogue", kind=TK.Audio)
    a2 = otio.schema.Track(name="A2 Music", kind=TK.Audio)

    def clip_start_f(cid: str) -> int:
        ci = clips_map[cid]
        p = D.media_path(root, ci, cfg, for_timeline=True)
        return _tc_start_f(ci, p, rate)

    def clip_ref(cid: str) -> otio.schema.ExternalReference:
        ci = clips_map[cid]
        p = D.media_path(root, ci, cfg, for_timeline=True)
        clip_fps = ci.get("fps_float")
        if ci.get("nb_frames") and clip_fps and abs(float(clip_fps) - rate) < 0.05:
            avail = int(ci["nb_frames"])
        else:
            avail = TC.s2f(ci.get("duration_s", 1), fps)
        return _ext_ref(p, avail, rate, start_f=_tc_start_f(ci, p, rate))

    # V1 + A1 (A-roll video + untouched dialogue audio, linked per segment via Resolve_OTIO Link Group ID)
    link_group_id = 0
    for c in edl_res.get("cuts", []):
        vid_cid = c.get("angle") or c["clip"]
        aud_cid = c["clip"]
        base_name = f"{vid_cid} {c['id']}"
        has_audio = bool(clips_map[aud_cid].get("has_audio"))
        gosling_meta = {"id": c["id"], "role": c.get("role"), "note": c.get("note", ""), "text": c.get("text", "")[:120]}
        v_meta: dict[str, Any] = {"gosling": dict(gosling_meta)}
        a_meta: dict[str, Any] = {"gosling": dict(gosling_meta)}
        if has_audio:
            link_group_id += 1
            v_meta["Resolve_OTIO"] = {"Link Group ID": link_group_id}
            a_meta["Resolve_OTIO"] = {"Link Group ID": link_group_id}
        v_sr = _tr(clip_start_f(vid_cid) + c["src_in_f"], c["dur_f"], rate)
        v1.append(otio.schema.Clip(name=base_name, media_reference=clip_ref(vid_cid), source_range=v_sr, metadata=v_meta))
        if has_audio:
            # Distinct clip name avoids FCP7/Resolve merging audio into empty stub
            a_sr = _tr(clip_start_f(aud_cid) + c["src_in_f"], c["dur_f"], rate)
            a1.append(otio.schema.Clip(name=f"{base_name} (A)", media_reference=clip_ref(aud_cid), source_range=a_sr, metadata=a_meta))
        else:
            a1.append(otio.schema.Gap(source_range=_tr(0, c["dur_f"], rate)))

    # V2 B-roll
    cursor = 0
    for b in sorted(edl_res.get("broll", []), key=lambda x: x["tl_start_f"]):
        if b["tl_start_f"] > cursor:
            v2.append(otio.schema.Gap(source_range=_tr(0, b["tl_start_f"] - cursor, rate)))
        v2.append(otio.schema.Clip(
            name=f"{b['clip']} {b['id']}",
            media_reference=clip_ref(b["clip"]),
            source_range=_tr(clip_start_f(b["clip"]) + b["src_in_f"], b["dur_f"], rate),
            metadata={"gosling": {"id": b["id"], "reason": b.get("reason", "")}},
        ))
        cursor = b["tl_start_f"] + b["dur_f"]

    # V3 Graphics
    g_cursor = 0
    chroma_items = []
    for g in sorted(gfx_items, key=lambda x: x["tl_start_f"]):
        gp = Path(g["path"])
        if not gp.exists():
            continue
        if g["tl_start_f"] > g_cursor:
            v3.append(otio.schema.Gap(source_range=_tr(0, g["tl_start_f"] - g_cursor, rate)))
        v3.append(otio.schema.Clip(
            name=f"{g['template']} {g['id']}",
            media_reference=_ext_ref(gp, g["dur_f"], rate),
            source_range=_tr(0, g["dur_f"], rate),
            metadata={"gosling": {"id": g["id"], "template": g["template"], "chroma_key": g.get("chroma_key", False)}},
        ))
        if g.get("chroma_key"):
            chroma_items.append(g["id"])
        g_cursor = g["tl_start_f"] + g["dur_f"]

    # A2 Music (untouched, no processing)
    m_cursor = 0
    for mu in sorted(edl_res.get("music", []), key=lambda x: x["tl_start_f"]):
        if mu["tl_start_f"] > m_cursor:
            a2.append(otio.schema.Gap(source_range=_tr(0, mu["tl_start_f"] - m_cursor, rate)))
        a2.append(otio.schema.Clip(
            name=f"{mu['clip']} {mu['id']} (M)",
            media_reference=clip_ref(mu["clip"]),
            source_range=_tr(clip_start_f(mu["clip"]) + mu["src_in_f"], mu["dur_f"], rate),
        ))
        m_cursor = mu["tl_start_f"] + mu["dur_f"]

    # Attach chapters + markers to V1 track
    all_markers: list[dict] = []
    for ch in edl_res.get("chapters", []):
        all_markers.append({"kind": "chapter", "tl_f": ch["tl_f"], "dur_f": 1, "title": ch["title"]})
        v1.markers.append(otio.schema.Marker(
            name=ch["title"], color=otio.schema.MarkerColor.BLUE, marked_range=_tr(ch["tl_f"], 1, rate),
        ))
    for m in edl_res.get("markers", []):
        all_markers.append(m)
        col = otio.schema.MarkerColor.GREEN if m["kind"] == "punch_in" else (
            otio.schema.MarkerColor.YELLOW if m["kind"] == "retime" else otio.schema.MarkerColor.PURPLE
        )
        v1.markers.append(otio.schema.Marker(
            name=f"[{m['kind']}] {m.get('note', '')}".strip(),
            color=col, marked_range=_tr(m["tl_f"], m.get("dur_f", 1), rate),
        ))

    tl.tracks.append(v1)
    if len(v2):
        tl.tracks.append(v2)
    if len(v3):
        tl.tracks.append(v3)
    tl.tracks.append(a1)
    if len(a2):
        tl.tracks.append(a2)

    P.timeline.mkdir(parents=True, exist_ok=True)
    formats = tl_cfg.get("formats", ["otio", "fcpxml"])
    written: list[str] = []

    if "otio" in formats:
        otio_path = P.timeline / "main.otio"
        otio.adapters.write_to_file(tl, str(otio_path))
        written.append(str(otio_path.relative_to(root)))

    if "fcpxml" in formats:
        fcpxml_path = P.timeline / "main.fcpxml"
        try:
            tl_fcpx = tl.deepcopy()
            for clip in tl_fcpx.find_clips():
                ref = clip.media_reference
                if isinstance(ref, otio.schema.ExternalReference) and ref.target_url and not ref.target_url.startswith("file://"):
                    ref.target_url = Path(ref.target_url).as_uri()
            otio.adapters.write_to_file(tl_fcpx, str(fcpxml_path), adapter_name="fcpx_xml")
            written.append(str(fcpxml_path.relative_to(root)))
        except Exception as e:
            lg.warning("fcpx_xml adapter failed (%s); falling back to fcp_xml", e)
            warnings.append(f"fcpx_xml export failed ({e}); check adapter or use main.otio")

    markers_path = P.timeline / "markers.edl"
    _write_markers_edl(sorted(all_markers, key=lambda x: x["tl_f"]), fps, start_h, tl_name, markers_path)
    written.append(str(markers_path.relative_to(root)))

    ccfg = C.stage_cfg(cfg, "captions")
    srt_path = P.timeline / "subtitles.srt"
    srt_count = _write_timeline_srt(root, edl_res, fps, srt_path,
                                    int(ccfg.get("max_chars_per_line", 38)), int(ccfg.get("max_lines", 2)))
    if srt_count:
        written.append(str(srt_path.relative_to(root)))

    report = {
        "schema_version": 1,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "timeline_name": tl_name,
        "fps": edl_res["fps"],
        "fps_label": TC.fps_label(fps),
        "resolution": C.get(cfg, "output.resolution", [1920, 1080]),
        "aspect": C.get(cfg, "output.aspect", "16:9"),
        "start_tc": TC.tc(0, fps, start_h),
        "total_f": edl_res["total_f"],
        "total_s": edl_res["total_s"],
        "total_tc": edl_res["total_tc"],
        "tracks": [t.name for t in tl.tracks],
        "counts": {
            "cuts": len(edl_res.get("cuts", [])),
            "broll": len(edl_res.get("broll", [])),
            "graphics": len(gfx_items),
            "music": len(edl_res.get("music", [])),
            "markers": len(all_markers),
            "subtitles": srt_count,
        },
        "chroma_key_graphics": chroma_items,
        "fps_mismatches": fps_mismatches,
        "files": written,
        "warnings": warnings,
    }
    report_path = P.timeline / "timeline_report.json"
    io_atomic.write_json(report_path, report)
    written.append(str(report_path.relative_to(root)))

    return {
        "summary": f"built timeline '{tl_name}' ({edl_res['total_s']:.1f}s @ {TC.fps_label(fps)}fps, {len(written)} files)",
        "files": written,
        "report": report,
        "warnings": warnings,
        "next": "uv run python scripts/resolve_handoff.py",
    }


if __name__ == "__main__":
    ap = cli.parser(__doc__, stage="timeline_build")
    ap.add_argument("--name", default=None, help="timeline name override")
    cli.run(main, ap)
