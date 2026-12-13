"""S2 conditional diarization (pyannote.audio) with --probe mode.

Only runs when stages.transcribe.diarize is true or "probe".
Checks HF_TOKEN env var (never stores the token in JSON). Uses PyTorch MPS on Apple Silicon (fp32) or CPU.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, io_atomic, log, media, review as R, timecode as TC


def _load_pipeline(token: str):
    try:
        import torch
        from pyannote.audio import Pipeline
    except ImportError as e:
        raise cli.Exit(
            cli.BLOCKED,
            summary="pyannote.audio is not installed (optional extra for shared-mic diarization)",
            next="uv sync --extra diarize",
            errors=[str(e)],
        )
    pipe = Pipeline.from_pretrained("pyannote/speaker-diarization-3.1", use_auth_token=token)
    if media.IS_APPLE_SILICON and torch.backends.mps.is_available():
        pipe.to(torch.device("mps"))
    return pipe


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    lg = log.get("diarize", root, quiet=args.json)
    tcfg = C.stage_cfg(cfg, "transcribe")

    mode = "probe" if args.probe else tcfg.get("diarize")
    if mode not in (True, "probe"):
        return {"summary": "diarization disabled (stages.transcribe.diarize is false/null); nothing to do", "skipped": True}

    env_name = tcfg.get("hf_token_env", "HF_TOKEN")
    token = os.environ.get(env_name)
    if not token:
        raise cli.Exit(
            cli.NEEDS_INPUT,
            summary=f"${env_name} is not set in environment; pyannote requires a Hugging Face token",
            next=f"export {env_name}=... (never stored in JSON) and re-run",
        )

    only = cli.only_set(args)
    targets = [c for c in D.clips(root).values()
               if c.get("has_audio") and c.get("role") not in ("music", "still")
               and (not only or c["id"] in only)]
    if not targets:
        return {"summary": "no speech clips to diarize", "skipped": True}

    if args.dry_run:
        return {"summary": f"dry-run: would diarize {len(targets)} clip(s) (mode={mode})"}

    pipe = _load_pipeline(token)
    num_spk = tcfg.get("num_speakers") or None
    if num_spk == 0:
        num_spk = None
    probe_s = float(tcfg.get("probe_minutes", 3)) * 60.0 if mode == "probe" else None

    results = {}
    review_added = 0
    for c in targets:
        cid = c["id"]
        out_path = P.speakers(cid)
        if mode != "probe" and out_path.exists() and not args.force:
            prev = io_atomic.read_json(out_path)
            results[cid] = {"speakers": prev.get("speakers", []), "cached": True}
            continue

        src = D.media_path(root, c, cfg, for_timeline=False)
        lg.info("diarizing %s (mode=%s, num_speakers=%s)", cid, mode, num_spk)
        with tempfile.TemporaryDirectory(prefix="diar-") as td:
            wav = media.extract_wav(src, Path(td) / f"{cid}.wav", sr=16000, start=0.0 if probe_s else None, dur=probe_s)
            kwargs = {"num_speakers": int(num_spk)} if num_spk else {}
            diar = pipe(str(wav), **kwargs)

        turns = []
        speakers = set()
        for turn, _, spk in diar.itertracks(yield_label=True):
            speakers.add(spk)
            turns.append({"s": round(float(turn.start), 3), "e": round(float(turn.end), 3), "spk": spk})

        # Detect speaker overlaps & very short/low-confidence turns
        overlaps = []
        for a, b in zip(turns, turns[1:]):
            if b["s"] < a["e"] - 0.15 and b["spk"] != a["spk"]:
                overlaps.append({"s": b["s"], "e": min(a["e"], b["e"]), "speakers": [a["spk"], b["spk"]]})

        results[cid] = {"speakers": sorted(speakers), "turns": len(turns), "overlaps": len(overlaps)}

        if mode != "probe":
            io_atomic.write_json(out_path, {
                "schema_version": 1, "clip": cid, "speakers": sorted(speakers),
                "turns": turns, "overlaps": overlaps,
            })
            for ov in overlaps[:10]:
                R.add(root, cfg=cfg, stage="transcribe", kind="speaker_overlap", severity="low",
                      clip=cid, time_hint=TC.hms(ov["s"]),
                      question=f"Overlapping speakers ({', '.join(ov['speakers'])}) at {TC.hms(ov['s'])} in {cid}.",
                      options=[
                          {"key": "a", "label": f"Assign to {ov['speakers'][0]}", "default": True},
                          {"key": "b", "label": f"Assign to {ov['speakers'][1]}"},
                      ],
                      evidence=ov, dedupe_key=f"overlap:{cid}:{int(ov['s'])}")
                review_added += 1

    if mode == "probe":
        max_spk = max((len(r["speakers"]) for r in results.values()), default=0)
        return {
            "summary": f"probe found up to {max_spk} distinct speaker(s) in first {tcfg.get('probe_minutes', 3)} min",
            "mode": "probe",
            "results": results,
            "next": "confirm with human, then set stages.transcribe.diarize to true or false via config_set.py",
        }

    return {
        "summary": f"diarized {len(results)} clip(s); run merge_speakers.py to attach speaker labels",
        "results": results,
        "review_added": review_added,
        "next": "uv run python scripts/merge_speakers.py",
    }


if __name__ == "__main__":
    ap = cli.parser(__doc__, stage="transcribe")
    ap.add_argument("--probe", action="store_true", help="test only the first probe_minutes and report speaker count")
    cli.run(main, ap)
