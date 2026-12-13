"""S3 analyze (4/4): validate Analyst-authored 03_analysis/<clip>.notes.json files.

Checks schema, scene index bounds, raises doubts for confidence < 0.5 or sensitive/avoid-list hits,
and records the `analyze` stage as complete once every video clip is validated (or when describe_shots=false).
"""
from __future__ import annotations

import sys
from pathlib import Path

from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, io_atomic, review as R, schemas, stage as S, timecode as TC


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    acfg = C.stage_cfg(cfg, "analyze")
    avoid = [str(x).lower() for x in (acfg.get("avoid") or [])]
    only = cli.only_set(args)

    vclips = [c for c in D.clips(root).values() if c.get("has_video") and c.get("role") != "still"]
    targets = [c for c in vclips if not only or c["id"] in only]

    errors: list[str] = []
    warnings: list[str] = []
    outputs: list[Path] = []
    review_added = 0
    validated = []

    for c in targets:
        cid = c["id"]
        sc_path = P.scenes(cid)
        if not sc_path.exists():
            errors.append(f"{cid}: missing {sc_path.relative_to(root)} (run scenes.py first)")
            continue
        outputs.append(sc_path)
        if P.silence(cid).exists():
            outputs.append(P.silence(cid))
        outputs.extend(P.sheets(cid))

        notes_path = P.notes(cid)
        if not acfg.get("describe_shots", True) and not notes_path.exists():
            validated.append(cid)
            continue
        if not notes_path.exists():
            errors.append(f"{cid}: missing {notes_path.relative_to(root)} (Analyst must author notes from contact sheet)")
            continue

        raw = io_atomic.read_json(notes_path)
        try:
            nf = schemas.NotesFile.model_validate(raw)
        except ValidationError as e:
            errors.extend(f"{cid} notes: {m}" for m in schemas.format_errors(e))
            continue

        scenes = io_atomic.read_json(sc_path).get("scenes", [])
        scene_by_idx = {s["index"]: s for s in scenes}
        seen = set()
        for sn in nf.scenes:
            if sn.scene not in scene_by_idx:
                errors.append(f"{cid}: scene {sn.scene} out of range (valid: 0..{len(scenes) - 1})")
                continue
            if sn.scene in seen:
                errors.append(f"{cid}: duplicate note for scene {sn.scene}")
            seen.add(sn.scene)
            t_s = scene_by_idx[sn.scene]["start_s"]

            # Doubt: low confidence
            if sn.confidence < 0.5 and not args.dry_run:
                R.add(root, cfg=cfg, stage="analyze", kind="low_conf_shot", severity="low",
                      clip=cid, time_hint=TC.hms(t_s),
                      question=f"Low visual confidence ({sn.confidence:.2f}) on {cid} scene {sn.scene} ({sn.subject}). Usable?",
                      options=[
                          {"key": "a", "label": f"Keep ({sn.usability})", "default": True},
                          {"key": "b", "label": "Exclude this scene"},
                      ],
                      evidence={"scene": sn.scene, "subject": sn.subject, "confidence": sn.confidence},
                      dedupe_key=f"shotconf:{cid}:{sn.scene}")
                review_added += 1

            # Doubt: sensitive or avoid-list match
            haystack = f"{sn.subject} {sn.description} {sn.screen_state or ''} {' '.join(sn.tags)}".lower()
            matched_avoid = [a for a in avoid if a and a in haystack]
            if (sn.sensitive or matched_avoid) and not args.dry_run:
                why = f"matches avoid-list ({', '.join(matched_avoid)})" if matched_avoid else "flagged sensitive/private"
                R.add(root, cfg=cfg, stage="analyze", kind="sensitive_scene", severity="high",
                      clip=cid, time_hint=TC.hms(t_s),
                      question=f"{cid} scene {sn.scene} ({TC.hms(t_s)}) {why}: '{sn.subject}'. Exclude from edit?",
                      options=[
                          {"key": "a", "label": "Exclude completely", "default": True},
                          {"key": "b", "label": "Safe to use"},
                      ],
                      evidence={"scene": sn.scene, "subject": sn.subject, "matched_avoid": matched_avoid},
                      dedupe_key=f"sens:{cid}:{sn.scene}")
                review_added += 1

        missing_sc = sorted(set(scene_by_idx) - seen)
        if missing_sc:
            warnings.append(f"{cid}: scenes without notes: {missing_sc[:10]}")
        outputs.append(notes_path)
        validated.append(cid)

    if errors:
        raise cli.Exit(cli.ERROR, summary=f"notes validation failed with {len(errors)} error(s)", errors=errors, warnings=warnings)

    # Also include any beats files in outputs
    for bp in P.analysis.glob("*.beats.json"):
        outputs.append(bp)

    if not args.dry_run and not only:
        S.finish(root, "analyze", outputs=outputs, extra={"clips": validated})

    return {
        "summary": f"validated analysis for {len(validated)} clip(s)",
        "validated": validated,
        "review_added": review_added,
        "warnings": warnings,
        "next": "uv run python scripts/status.py",
    }


if __name__ == "__main__":
    cli.run(main, cli.parser(__doc__, stage="analyze"))
