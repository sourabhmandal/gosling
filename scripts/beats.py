"""S3 analyze (optional, cinematic): librosa beat-grid analysis on music clips.

Analysis only — audio is never processed or altered. Writes 03_analysis/<clip>.beats.json.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, io_atomic, log, media


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    lg = log.get("beats", root, quiet=args.json)
    only = cli.only_set(args)

    targets = [c for c in D.clips(root).values()
               if c.get("role") == "music" and c.get("has_audio")
               and (not only or c["id"] in only)]
    if not targets:
        return {"summary": "no music clips found for beat analysis", "skipped": True}

    try:
        import librosa
    except ImportError:
        raise cli.Exit(cli.BLOCKED, summary="librosa is not installed (optional extra for cinematic beat grids)",
                       next="uv sync --extra beats")

    done, cached = [], []
    for c in targets:
        cid = c["id"]
        out_path = P.beats(cid)
        if out_path.exists() and not args.force:
            cached.append(cid)
            continue
        if args.dry_run:
            done.append(cid)
            continue
        src = Path(c["path"])
        lg.info("analyzing beats for %s", cid)
        with tempfile.TemporaryDirectory(prefix="beats-") as td:
            wav = media.extract_wav(src, Path(td) / f"{cid}.wav", sr=22050)
            y, sr = librosa.load(str(wav), sr=22050, mono=True)
            tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr)
            times = librosa.frames_to_time(beat_frames, sr=sr)
            bpm = float(tempo[0]) if hasattr(tempo, "__len__") else float(tempo)
        io_atomic.write_json(out_path, {
            "schema_version": 1,
            "clip": cid,
            "bpm": round(bpm, 2),
            "beat_count": len(times),
            "beats_s": [round(float(t), 3) for t in times],
        })
        done.append(cid)

    return {
        "summary": f"beat grids: {len(done)} computed, {len(cached)} cached",
        "processed": done, "cached": cached,
    }


if __name__ == "__main__":
    cli.run(main, cli.parser(__doc__, stage="analyze"))
