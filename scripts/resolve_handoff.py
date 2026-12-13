"""S10 Resolve handoff: generate 06_timeline/IMPORT.md for DaVinci Resolve Free on macOS
and mark the `timeline_build` stage complete.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, io_atomic, stage as S


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    report_path = P.timeline / "timeline_report.json"
    if not report_path.exists():
        raise cli.Exit(cli.BLOCKED, summary="06_timeline/timeline_report.json missing; run build_otio.py first")

    rep = io_atomic.read_json(report_path)
    w, h = rep.get("resolution", [1920, 1080])
    fps = rep.get("fps_label", "30")
    tl_name = rep.get("timeline_name", "main")
    files = rep.get("files", [])
    chroma = rep.get("chroma_key_graphics", [])
    mismatches = rep.get("fps_mismatches", [])
    counts = rep.get("counts", {})

    preferred = "06_timeline/main.otio" if "06_timeline/main.otio" in files else "06_timeline/main.fcpxml"
    alt = "06_timeline/main.fcpxml" if preferred.endswith(".otio") and "06_timeline/main.fcpxml" in files else None

    md = [
        f"# DaVinci Resolve Free Import Guide — `{tl_name}`",
        "",
        f"- **Resolution:** `{w} x {h}` ({rep.get('aspect', '16:9')})",
        f"- **Frame rate:** `{fps} fps`",
        f"- **Start timecode:** `{rep.get('start_tc', '01:00:00:00')}`",
        f"- **Duration:** `{rep.get('total_tc')}` ({rep.get('total_s')}s)",
        f"- **Tracks:** {', '.join(rep.get('tracks', []))}",
        f"- **Contents:** {counts.get('cuts', 0)} A-roll cuts, {counts.get('broll', 0)} B-roll clips, "
        f"{counts.get('graphics', 0)} graphics, {counts.get('markers', 0)} markers, {counts.get('subtitles', 0)} subtitles",
        "",
        "## 1. Set Project Settings FIRST (before importing)",
        "",
        "DaVinci Resolve locks timeline frame rate once the first timeline is created.",
        "",
        "1. Open DaVinci Resolve Free on macOS and create a new project.",
        "2. Open **File → Project Settings → Master Settings**:",
        f"   - **Timeline resolution:** `{w} x {h}`",
        f"   - **Timeline frame rate:** `{fps}`",
        f"   - **Playback frame rate:** `{fps}`",
        "3. Click **Save**.",
        "",
        "## 2. Import the Timeline",
        "",
        f"1. Choose **File → Import → Timeline…** and select `{preferred}`"
        + (f" (if Resolve complains, try `{alt}` instead)." if alt else "."),
        "2. In the import dialog:",
        "   - Leave **Automatically import source clips into media pool** checked (links directly to originals in `01_raw/`).",
        "   - Uncheck **Use sizing information** unless you want Resolve to rescale clips.",
        "3. Click **OK**.",
        f"4. **If Resolve prompts _\"clips were not yet found\"_:** click **Yes** and select the project folder (`{root}`) so it scans both `01_raw/` and `07_exports/graphics/` (or add `{root}` under **DaVinci Resolve → Preferences → Media Storage** first, or import `{alt or preferred}`).",
        "",
    ]

    if counts.get("subtitles", 0) > 0:
        md += [
            "## 3. Import Subtitles (SRT)",
            "",
            "1. Drag `06_timeline/subtitles.srt` into the Media Pool.",
            "2. Drag it onto the timeline to create a Subtitle Track starting at `01:00:00:00`.",
            "",
        ]

    if counts.get("markers", 0) > 0:
        md += [
            "## 4. Import Chapter & Edit Markers (if not already present on V1)",
            "",
            "1. Right-click the timeline in the Media Pool → **Timelines → Import → Timeline Markers from EDL…**",
            "2. Select `06_timeline/markers.edl`.",
            "   - **Blue:** chapters | **Green:** punch-in suggestions (110–120% scale) | **Yellow:** retime/speed-up suggestions.",
            "",
        ]

    if chroma:
        md += [
            "## Chroma-Key Graphics Note",
            "",
            f"HyperFrames rendered these graphics with green-screen fallback (`#00FF00`) because alpha export was unavailable: `{', '.join(chroma)}`.",
            "In Resolve: select those clips on **V3 Graphics**, open the **Fusion** or **Color** page (3D Keyer / Delta Keyer), and key out `#00FF00`.",
            "",
        ]

    if mismatches:
        md += [
            "## Mixed Frame Rate Note",
            "",
            "These clips have a different source frame rate than the timeline; verify playback smoothness in Resolve:",
            *[f"- `{m['clip']}`: {m['clip_fps']} fps (timeline is {m['timeline_fps']} fps)" for m in mismatches],
            "",
        ]

    md += [
        "## Audio Note",
        "",
        "All audio (A1 Dialogue, A2 Music) was placed **untouched** with zero processing. Mix and level in Fairlight as you prefer.",
        "",
        "## Want Revisions After Watching?",
        "",
        "- Tell the agent what to change (e.g., *\"cut the second story\"*, *\"intro is too slow\"*) — the **`revise`** skill updates only the affected stage.",
        "- Or make manual edits in Resolve, export `.otio`/`.fcpxml` to `06_timeline/roundtrip/`, and run `uv run python scripts/timeline_sync.py` so manual cuts are locked.",
        "",
    ]

    import_md = P.timeline / "IMPORT.md"
    if not args.dry_run:
        io_atomic.write_text(import_md, "\n".join(md))
        outs = [root / f for f in files] + [import_md]
        S.finish(root, "timeline_build", outputs=outs, extra={"timeline_name": tl_name})

    return {
        "summary": f"Resolve handoff ready: {import_md.relative_to(root)}",
        "import_md": str(import_md.relative_to(root)),
        "chroma_key_count": len(chroma),
    }


if __name__ == "__main__":
    cli.run(main, cli.parser(__doc__, stage="timeline_build"))
