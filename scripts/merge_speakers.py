"""Merge speaker labels into 04_transcripts/<clip>.words.json from either:
  - diarization output (04_transcripts/<clip>.speakers.json), OR
  - per-clip speaker map (project.json -> stages.transcribe.clip_speakers) when speaker_from == 'clip'.

Applies friendly names from stages.transcribe.speaker_names if set.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, io_atomic


def _speaker_at(t_start: float, t_end: float, turns: list[dict]) -> str | None:
    best_spk, best_ov = None, 0.0
    mid = (t_start + t_end) / 2.0
    for tr in turns:
        ov = min(t_end, tr["e"]) - max(t_start, tr["s"])
        if ov > best_ov:
            best_ov, best_spk = ov, tr["spk"]
    if best_spk is not None:
        return best_spk
    # fallback: nearest turn within 1.0s
    nearest = min(turns, key=lambda tr: min(abs(mid - tr["s"]), abs(mid - tr["e"])), default=None)
    if nearest and min(abs(mid - nearest["s"]), abs(mid - nearest["e"])) <= 1.0:
        return nearest["spk"]
    return None


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    tcfg = C.stage_cfg(cfg, "transcribe")
    source = tcfg.get("speaker_from", "diarization")
    clip_map = tcfg.get("clip_speakers") or {}
    name_map = tcfg.get("speaker_names") or {}
    only = cli.only_set(args)

    updated = []
    for cid in D.clips(root):
        if only and cid not in only:
            continue
        wf_path = P.words(cid)
        if not wf_path.exists():
            continue
        wf = io_atomic.read_json(wf_path)
        words = wf.get("words", [])
        speakers: set[str] = set()

        if source == "clip":
            spk = clip_map.get(cid)
            if not spk:
                continue
            spk = name_map.get(spk, spk)
            for w in words:
                w["spk"] = spk
            speakers.add(spk)
        else:
            sp_path = P.speakers(cid)
            if not sp_path.exists():
                continue
            turns = io_atomic.read_json(sp_path).get("turns", [])
            for w in words:
                raw_spk = _speaker_at(w["s"], w["e"], turns)
                if raw_spk:
                    mapped = name_map.get(raw_spk, raw_spk)
                    w["spk"] = mapped
                    speakers.add(mapped)

        wf["speakers"] = sorted(speakers)
        if not args.dry_run:
            io_atomic.write_json(wf_path, wf)
        updated.append({"clip": cid, "speakers": wf["speakers"]})

    return {
        "summary": f"merged speaker labels into {len(updated)} transcript(s) (source={source})",
        "source": source,
        "updated": updated,
    }


if __name__ == "__main__":
    cli.run(main, cli.parser(__doc__, stage="transcribe"))
