"""S8 graphics-plan validator: validate 05_edl/graphics.json against edl.resolved.json and templates.

Checks:
  - Template exists and required params are provided
  - Anchor word is inside a kept cut in edl.resolved.json
  - Doubt triggers: text overflow (> max_chars), inconsistent name spellings across items,
    and graphics overlapping scenes where the Analyst flagged `on_screen_text: true`
Writes 05_edl/graphics.resolved.json and marks `graphics_plan` complete.
"""
from __future__ import annotations

import difflib
import sys
from pathlib import Path
from typing import Any

from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, io_atomic, review as R, schemas, stage as S, timecode as TC
from list_templates import load_templates


def _scene_has_text(root: Path, clip: str, t_s: float) -> bool:
    P = C.Paths(root)
    sc_doc = io_atomic.read_json(P.scenes(clip))
    nt_doc = io_atomic.read_json(P.notes(clip))
    if not sc_doc or not nt_doc:
        return False
    notes_by_sc = {n["scene"]: n for n in nt_doc.get("scenes", [])}
    for sc in sc_doc.get("scenes", []):
        if sc["start_s"] <= t_s <= sc["end_s"]:
            return bool(notes_by_sc.get(sc["index"], {}).get("on_screen_text"))
    return False


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    gfx_path = Path(args.graphics) if args.graphics else P.graphics
    if not gfx_path.exists():
        raise cli.Exit(cli.ERROR, summary=f"graphics plan not found: {gfx_path}")
    if not P.edl_resolved.exists():
        raise cli.Exit(cli.BLOCKED, summary="05_edl/edl.resolved.json missing; run validate_edl.py first")

    raw = io_atomic.read_json(gfx_path)
    try:
        gf = schemas.GraphicsFile.model_validate(raw)
    except ValidationError as e:
        raise cli.Exit(cli.ERROR, summary="graphics.json schema validation failed", errors=schemas.format_errors(e))

    edl_res = io_atomic.read_json(P.edl_resolved)
    fps = TC.parse_fps(edl_res["fps"])
    tl_total_f = int(edl_res["total_f"])
    templates = load_templates(root)
    style = C.get(cfg, "preferences.style", {}) or {}
    colors = style.get("colors", {}) or {}
    fonts = style.get("fonts", ["Inter"]) or ["Inter"]

    errors: list[str] = []
    warnings: list[str] = []
    resolved_items: list[dict[str, Any]] = []
    review_added = 0
    seen_names: list[str] = []

    words_cache: dict[str, list[dict]] = {}

    def word_to_tl(ref: schemas.WordRef, what: str) -> tuple[int, float] | None:
        if ref.clip not in words_cache:
            if not P.words(ref.clip).exists():
                errors.append(f"{what}: unknown or untranscribed clip '{ref.clip}'")
                return None
            words_cache[ref.clip] = D.words(root, ref.clip, prefer_clean=True)
        ws = words_cache[ref.clip]
        if ref.word >= len(ws):
            errors.append(f"{what}: word {ref.word} >= word count {len(ws)} in {ref.clip}")
            return None
        w_s = float(ws[ref.word]["s"])
        for rc in edl_res.get("cuts", []):
            if rc["clip"] == ref.clip and rc["in_word"] is not None and rc["in_word"] <= ref.word <= rc["out_word"]:
                off = max(0, TC.s2f(w_s, fps) - rc["src_in_f"])
                return rc["tl_start_f"] + min(off, rc["dur_f"] - 1), w_s
        errors.append(f"{what}: word {ref.word} of {ref.clip} is not inside any kept cut")
        return None

    for i, item in enumerate(gf.items):
        gid = item.id or f"g{i + 1:03d}"
        if args.fix and not item.id:
            item.id = gid
        if item.template not in templates:
            errors.append(f"items[{i}] ({gid}): unknown template '{item.template}' (available: {sorted(templates)})")
            continue
        tm = templates[item.template]
        anchor = word_to_tl(item.at, f"items[{i}] ({gid})")
        if anchor is None:
            continue
        tl_f, src_s = anchor
        dur_s = float(item.dur_s or tm.get("default_duration_s", 4.0))
        dur_f = min(TC.s2f(dur_s, fps), max(1, tl_total_f - tl_f))

        # Merge style defaults + template param defaults + item params
        merged_params: dict[str, Any] = {}
        for pname, pdef in tm.get("params", {}).items():
            if pdef.get("default") is not None:
                merged_params[pname] = pdef["default"]
        if colors.get("primary"):
            merged_params.setdefault("accent_color", colors["primary"])
            merged_params["accent_color"] = item.params.get("accent_color", colors["primary"])
        if colors.get("bg"):
            merged_params["bg_color"] = item.params.get("bg_color", colors["bg"])
        if colors.get("text"):
            merged_params["text_color"] = item.params.get("text_color", colors["text"])
        if fonts:
            merged_params["font"] = item.params.get("font", f"{fonts[0]}, -apple-system, BlinkMacSystemFont, sans-serif")
        merged_params.update(item.params)

        # Check required params & max_chars overflow doubt
        for pname, pdef in tm.get("params", {}).items():
            val = merged_params.get(pname)
            if pdef.get("required") and (val is None or str(val).strip() == ""):
                errors.append(f"items[{i}] ({gid}): missing required param '{pname}' for template '{item.template}'")
            max_c = pdef.get("max_chars")
            if max_c and isinstance(val, str) and len(val) > int(max_c):
                warnings.append(f"{gid}.{pname} ({len(val)} chars) overflows max_chars={max_c}")
                if not args.dry_run:
                    R.add(root, cfg=cfg, stage="graphics_plan", kind="text_overflow", severity="medium",
                          clip=item.at.clip, words=[item.at.word, item.at.word], time_hint=TC.hms(src_s),
                          question=f"Graphic {gid} ({item.template}.{pname}) has {len(val)} chars (max {max_c}): '{val}'. Shorten or keep?",
                          options=[
                              {"key": "a", "label": f"Truncate to {max_c} chars", "default": True},
                              {"key": "b", "label": "Keep full text"},
                              {"key": "c", "label": "Drop this graphic", "apply": [{"op": "drop_graphic", "graphic_id": gid}]},
                          ],
                          evidence={"param": pname, "value": val, "max_chars": max_c},
                          refs=[gid], dedupe_key=f"overflow:{gid}:{pname}")
                    review_added += 1

        # Track speaker names for inconsistent-spelling doubt
        if "name" in merged_params and isinstance(merged_params["name"], str):
            nm = merged_params["name"].strip()
            for prev_nm in seen_names:
                if prev_nm != nm and difflib.SequenceMatcher(None, prev_nm.lower(), nm.lower()).ratio() >= 0.8:
                    warnings.append(f"{gid}: name '{nm}' looks like a spelling variant of '{prev_nm}'")
                    if not args.dry_run:
                        R.add(root, cfg=cfg, stage="graphics_plan", kind="name_spelling_mismatch", severity="medium",
                              question=f"Name spelled two ways across graphics: '{prev_nm}' vs '{nm}'. Which is right?",
                              options=[
                                  {"key": "a", "label": prev_nm, "default": True},
                                  {"key": "b", "label": nm},
                              ],
                              evidence={"a": prev_nm, "b": nm}, refs=[gid], dedupe_key=f"namespell:{min(prev_nm, nm)}:{max(prev_nm, nm)}")
                        review_added += 1
            seen_names.append(nm)

        # Check overlap with Analyst on_screen_text
        if _scene_has_text(root, item.at.clip, src_s):
            warnings.append(f"{gid} ({item.template}) placed over scene with existing on-screen text")
            if not args.dry_run:
                R.add(root, cfg=cfg, stage="graphics_plan", kind="on_screen_text_overlap", severity="low",
                      clip=item.at.clip, words=[item.at.word, item.at.word], time_hint=TC.hms(src_s),
                      question=f"Graphic {gid} ({item.template}) lands over a shot with existing on-screen text at {TC.hms(src_s)}. Keep or drop?",
                      options=[
                          {"key": "a", "label": "Keep (adjust position in Resolve if needed)", "default": True},
                          {"key": "b", "label": "Drop this graphic", "apply": [{"op": "drop_graphic", "graphic_id": gid}]},
                      ],
                      refs=[gid], dedupe_key=f"txtoverlap:{gid}")
                review_added += 1

        resolved_items.append({
            "id": gid,
            "template": item.template,
            "tl_start_f": tl_f,
            "dur_f": dur_f,
            "dur_s": round(TC.f2s(dur_f, fps), 3),
            "alpha": bool(tm.get("alpha", True)),
            "params": merged_params,
            "review": item.review,
            "note": item.note,
        })

    if errors:
        raise cli.Exit(cli.ERROR, summary=f"graphics validation failed ({len(errors)} error(s))",
                       errors=errors, warnings=warnings)

    resolved_items.sort(key=lambda x: x["tl_start_f"])
    if not args.dry_run:
        io_atomic.backup(gfx_path, P.history)
        if args.fix:
            io_atomic.write_json(gfx_path, gf.model_dump(mode="json", exclude_none=True))
        if gf.people:
            cur_people = C.get(cfg, "people", {}) or {}
            C.set_(cfg, "people", C.deep_merge(cur_people, gf.people))
            C.save_project(root, cfg)
        io_atomic.write_json(P.graphics_resolved, {
            "schema_version": 1, "fps": edl_res["fps"], "items": resolved_items,
        })
        S.finish(root, "graphics_plan", outputs=[gfx_path, P.graphics_resolved], extra={"items": len(resolved_items)})

    return {
        "summary": f"graphics plan valid: {len(resolved_items)} item(s)",
        "items": len(resolved_items),
        "review_added": review_added,
        "warnings": warnings,
        "next": "uv run python scripts/render_graphics.py",
    }


if __name__ == "__main__":
    ap = cli.parser(__doc__, stage="graphics_plan")
    ap.add_argument("--graphics", default=None, help="path to graphics.json (default: 05_edl/graphics.json)")
    ap.add_argument("--fix", action="store_true", help="assign missing IDs")
    cli.run(main, ap)
