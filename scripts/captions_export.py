"""S4 captions: validate 04_transcripts/<clip>.clean.json and export <clip>.srt.

Strict contract:
  - Agent may change word text (`w`), casing, punctuation, and caption `groups`.
  - Agent may NEVER change word count, indexes (`i`), or timestamps (`s`, `e`). Rejected otherwise.
  - --init-from-raw seeds <clip>.clean.json from <clip>.words.json (applying glossary exact-case matches)
    so the Captions Editor only needs to polish text & grouping.
  - Flags single-occurrence low-confidence proper nouns not in the glossary into the review queue.
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, io_atomic, review as R, schemas, stage as S, timecode as TC


def _apply_glossary(words: list[dict], glossary: list[str]) -> list[dict]:
    if not glossary:
        return words
    gmap = {g.lower(): g for g in glossary if g}
    out = []
    for w in words:
        wc = dict(w)
        core = re.sub(r"^[^\w]+|[^\w]+$", "", wc["w"])
        if core.lower() in gmap:
            wc["w"] = wc["w"].replace(core, gmap[core.lower()], 1)
        out.append(wc)
    return out


def _auto_groups(words: list[dict], max_chars: int, max_lines: int) -> list[list[int]]:
    if not words:
        return []
    cap = max_chars * max_lines
    groups: list[list[int]] = []
    start = 0
    buf_len = 0
    for idx, w in enumerate(words):
        wlen = len(w["w"]) + (1 if buf_len else 0)
        gap = (w["s"] - words[idx - 1]["e"]) if idx > start else 0.0
        spk_change = idx > start and w.get("spk") != words[idx - 1].get("spk")
        if idx > start and (buf_len + wlen > cap or gap > 0.7 or spk_change):
            groups.append([start, idx - 1])
            start = idx
            buf_len = len(w["w"])
        else:
            buf_len += wlen
        if w["w"].endswith((".", "?", "!")) and (idx - start + 1) >= 4:
            groups.append([start, idx])
            start = idx + 1
            buf_len = 0
    if start < len(words):
        groups.append([start, len(words) - 1])
    return groups


def _wrap_lines(text: str, max_chars: int, max_lines: int) -> str:
    if len(text) <= max_chars or max_lines <= 1:
        return text
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > max_chars and len(lines) + 1 < max_lines:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return "\n".join(lines)


def _write_srt(words: list[dict], groups: list[tuple[int, int]] | list[list[int]],
               max_chars: int, max_lines: int, dst: Path) -> None:
    blocks = []
    for n, (lo, hi) in enumerate(groups, 1):
        chunk = words[lo:hi + 1]
        if not chunk:
            continue
        t0 = TC.srt_time(chunk[0]["s"])
        t1 = TC.srt_time(max(chunk[0]["s"] + 0.1, chunk[-1]["e"]))
        txt = " ".join(w["w"] for w in chunk)
        blocks.append(f"{n}\n{t0} --> {t1}\n{_wrap_lines(txt, max_chars, max_lines)}\n")
    io_atomic.write_text(dst, "\n".join(blocks))


def _check_proper_nouns(root: Path, cfg: dict, cid: str, words: list[dict]) -> int:
    glossary_low = {g.lower() for g in (C.get(cfg, "preferences.glossary", []) or [])}
    min_conf = float(C.get(cfg, "review.min_word_conf", 0.6))
    counts = Counter(re.sub(r"[^\w]", "", w["w"]).lower() for w in words)
    added = 0
    for idx, w in enumerate(words):
        token = re.sub(r"^[^\w]+|[^\w]+$", "", w["w"])
        if not token or len(token) < 3 or not token[0].isupper():
            continue
        # Skip sentence-initial words
        if idx == 0 or words[idx - 1]["w"].endswith((".", "?", "!")):
            continue
        if token.lower() in glossary_low:
            continue
        if counts[token.lower()] == 1 and w.get("conf", 1.0) < max(min_conf, 0.78):
            ctx = " ".join(x["w"] for x in words[max(0, idx - 4):min(len(words), idx + 5)])
            R.add(root, cfg=cfg, stage="captions", kind="proper_noun_spelling", severity="low",
                  clip=cid, words=[idx, idx], time_hint=TC.hms(w["s"]),
                  question=f"Is '{token}' spelled right in: \"{ctx}\"? (Adding the right spelling saves it to glossary.)",
                  options=[
                      {"key": "a", "label": f"Yes, '{token}' is right (add to glossary)", "default": True,
                       "apply": [{"op": "glossary_add", "term": token}]},
                      {"key": "b", "label": "Different spelling (provide correction)"},
                  ],
                  evidence={"word": token, "conf": w.get("conf"), "transcript": ctx},
                  dedupe_key=f"pnoun:{cid}:{idx}")
            added += 1
            if added >= 10:
                break
    return added


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    cli.require_upstream(root, "captions", cfg, force=args.force)

    ccfg = C.stage_cfg(cfg, "captions")
    max_chars = int(ccfg.get("max_chars_per_line", 38))
    max_lines = int(ccfg.get("max_lines", 2))
    glossary = C.get(cfg, "preferences.glossary", []) or []
    only = cli.only_set(args)

    word_files = [P.words(cid) for cid in D.clips(root) if P.words(cid).exists() and (not only or cid in only)]
    if not word_files:
        if not args.dry_run:
            S.finish(root, "captions", outputs=[], skipped=True)
        return {"summary": "no transcripts to caption (stage skipped)", "skipped": True}

    errors: list[str] = []
    outputs: list[Path] = []
    exported = []
    review_added = 0

    for wf_path in word_files:
        raw_doc = io_atomic.read_json(wf_path)
        cid = raw_doc["clip"]
        raw_words = raw_doc.get("words", [])
        clean_path = P.clean(cid)
        srt_path = P.srt(cid)

        if not raw_words:
            # No-speech clip
            continue

        if args.init_from_raw and (not clean_path.exists() or args.force):
            seeded = _apply_glossary(raw_words, glossary)
            groups = _auto_groups(seeded, max_chars, max_lines)
            if not args.dry_run:
                io_atomic.write_json(clean_path, {
                    "schema_version": 1, "clip": cid, "words": seeded, "groups": groups,
                })

        if not clean_path.exists():
            errors.append(f"{cid}: missing {clean_path.relative_to(root)} (create it or run with --init-from-raw)")
            continue

        clean_raw = io_atomic.read_json(clean_path)
        try:
            cf = schemas.CleanFile.model_validate(clean_raw)
        except ValidationError as e:
            errors.extend(f"{cid} clean: {m}" for m in schemas.format_errors(e))
            continue

        # Strict timestamp & word-count contract
        if len(cf.words) != len(raw_words):
            errors.append(f"{cid}: clean.json word count ({len(cf.words)}) != raw words.json ({len(raw_words)}). Never add or drop words.")
            continue

        ts_errs = 0
        for rw, cw in zip(raw_words, cf.words):
            if cw.i != rw["i"] or abs(cw.s - rw["s"]) > 1e-4 or abs(cw.e - rw["e"]) > 1e-4:
                errors.append(f"{cid}: word {rw['i']} timestamp/index modified (raw {rw['s']}-{rw['e']} vs clean {cw.s}-{cw.e})")
                ts_errs += 1
                if ts_errs >= 5:
                    errors.append(f"{cid}: ...stopping after 5 timestamp errors")
                    break
        if ts_errs:
            continue

        groups = [list(g) for g in cf.groups] if cf.groups else _auto_groups([w.model_dump() for w in cf.words], max_chars, max_lines)
        for gi, (lo, hi) in enumerate(groups):
            if lo < 0 or hi >= len(cf.words) or lo > hi:
                errors.append(f"{cid}: invalid caption group[{gi}] = [{lo}, {hi}]")
                break
        if errors:
            continue

        if not args.dry_run:
            _write_srt([w.model_dump() for w in cf.words], groups, max_chars, max_lines, srt_path)
            review_added += _check_proper_nouns(root, cfg, cid, [w.model_dump() for w in cf.words])

        outputs.extend([clean_path, srt_path])
        exported.append({"clip": cid, "words": len(cf.words), "captions": len(groups)})

    if errors:
        raise cli.Exit(cli.ERROR, summary=f"captions validation failed ({len(errors)} error(s))", errors=errors)

    if not args.dry_run and not only:
        S.finish(root, "captions", outputs=outputs, extra={"clips": len(exported)})

    return {
        "summary": f"validated & exported SRT for {len(exported)} clip(s)",
        "exported": exported,
        "review_added": review_added,
        "next": "uv run python scripts/status.py",
    }


if __name__ == "__main__":
    ap = cli.parser(__doc__, stage="captions")
    ap.add_argument("--init-from-raw", action="store_true",
                    help="seed <clip>.clean.json from raw <clip>.words.json with glossary + auto line grouping")
    cli.run(main, ap)
