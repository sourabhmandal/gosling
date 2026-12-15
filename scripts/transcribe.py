"""S2 transcribe: word-level transcription with pluggable macOS backends.

Backends:
  mlx-whisper     default on Apple Silicon (Metal/MLX)
  whisper.cpp     Metal CLI alternative (whisper-cli / whisper-cpp)
  faster-whisper  CPU fallback (and default on Intel Macs)

Writes 04_transcripts/<clip>.words.json (raw, immutable). Flags grouped low-confidence stretches
and long non-speech stretches into the review queue. Marks no-speech clips as `speech: false`.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, data as D, io_atomic, log, media, review as R, stage as S, timecode as TC

MLX_MODELS = {
    "tiny": "mlx-community/whisper-tiny-mlx",
    "base": "mlx-community/whisper-base-mlx",
    "base.en": "mlx-community/whisper-base.en-mlx",
    "small": "mlx-community/whisper-small-mlx",
    "small.en": "mlx-community/whisper-small.en-mlx",
    "medium": "mlx-community/whisper-medium-mlx",
    "large-v3": "mlx-community/whisper-large-v3-mlx",
    "large-v3-4bit": "mlx-community/whisper-large-v3-mlx-4bit",
    "large-v3-turbo": "mlx-community/whisper-large-v3-turbo",
    "distil-large-v3": "mlx-community/distil-whisper-large-v3",
}
FALLBACK_MODELS = ["large-v3-turbo", "distil-large-v3", "large-v3-4bit", "medium", "small"]


def _ram_gb() -> float | None:
    try:
        out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip()
        return int(out) / (1 << 30)
    except Exception:
        return None


def _choose_backend(requested: str) -> str:
    if requested != "auto":
        return requested
    if media.IS_APPLE_SILICON:
        try:
            import mlx_whisper  # noqa: F401
            return "mlx-whisper"
        except ImportError:
            pass
    try:
        import faster_whisper  # noqa: F401
        return "faster-whisper"
    except ImportError:
        pass
    if media.which("whisper-cli") or media.which("whisper-cpp"):
        return "whisper.cpp"
    raise cli.Exit(cli.BLOCKED, summary="no transcription backend available (mlx-whisper, faster-whisper, or whisper.cpp)")


def _run_mlx(wav: Path, model: str, lang: str | None) -> tuple[list[dict], str | None]:
    import mlx_whisper
    repo = MLX_MODELS.get(model, model)
    # verbose=False enables mlx-whisper's stderr tqdm progress bar without touching stdout
    kwargs: dict[str, Any] = {"path_or_hf_repo": repo, "word_timestamps": True, "verbose": False}
    if lang and lang != "auto":
        kwargs["language"] = lang
    res = mlx_whisper.transcribe(str(wav), **kwargs)
    words: list[dict] = []
    for seg in res.get("segments", []) or []:
        for w in seg.get("words", []) or []:
            text = (w.get("word") or "").strip()
            if not text:
                continue
            words.append({
                "i": len(words),
                "w": text,
                "s": round(float(w.get("start", 0.0)), 3),
                "e": round(float(w.get("end", w.get("start", 0.0))), 3),
                "conf": round(float(w.get("probability", 1.0)), 3),
            })
    return words, res.get("language")


def _run_faster(wav: Path, model: str, lang: str | None) -> tuple[list[dict], str | None]:
    from faster_whisper import WhisperModel
    m = WhisperModel(model, device="cpu", compute_type="int8")
    segs, info = m.transcribe(str(wav), language=None if (not lang or lang == "auto") else lang,
                              word_timestamps=True, vad_filter=True)
    words: list[dict] = []
    for seg in segs:
        for w in seg.words or []:
            text = (w.word or "").strip()
            if not text:
                continue
            words.append({
                "i": len(words),
                "w": text,
                "s": round(float(w.start), 3),
                "e": round(float(w.end), 3),
                "conf": round(float(getattr(w, "probability", 1.0)), 3),
            })
    return words, getattr(info, "language", None)


def _run_whisper_cpp(wav: Path, model: str, lang: str | None) -> tuple[list[dict], str | None]:
    bin_path = media.which("whisper-cli") or media.which("whisper-cpp")
    if not bin_path:
        raise RuntimeError("whisper-cli / whisper-cpp not found on PATH")
    with tempfile.TemporaryDirectory(prefix="wcpp-") as td:
        out_prefix = Path(td) / "out"
        cmd = [bin_path, "-m", model, "-f", str(wav), "-ojf", "-of", str(out_prefix)]
        if lang and lang != "auto":
            cmd += ["-l", lang]
        media.run(cmd, keep_awake=True)
        raw = io_atomic.read_json(Path(f"{out_prefix}.json"), default={})
        words: list[dict] = []
        for seg in raw.get("transcription", []) or []:
            for tok in seg.get("tokens", []) or []:
                text = (tok.get("text") or "").strip()
                if not text or text.startswith("["):
                    continue
                offs = tok.get("offsets") or {}
                words.append({
                    "i": len(words),
                    "w": text,
                    "s": round(float(offs.get("from", 0)) / 1000.0, 3),
                    "e": round(float(offs.get("to", 0)) / 1000.0, 3),
                    "conf": round(float(tok.get("p", 1.0)), 3),
                })
        return words, (raw.get("result") or {}).get("language")


def _transcribe_with_retry(wav: Path, backend: str, model: str, lang: str | None, lg) -> tuple[list[dict], str | None, str]:
    runner = {"mlx-whisper": _run_mlx, "faster-whisper": _run_faster, "whisper.cpp": _run_whisper_cpp}[backend]
    last_err: Exception | None = None
    for attempt in range(2):
        try:
            words, det_lang = runner(wav, model, lang)
            return words, det_lang, model
        except Exception as e:
            last_err = e
            lg.warning("attempt %d with %s/%s failed: %s", attempt + 1, backend, model, e)
    # Offer/fallback hint
    smaller = [m for m in FALLBACK_MODELS if m != model]
    raise RuntimeError(f"{backend}/{model} failed after retry: {last_err}. Try a smaller model: {', '.join(smaller)}")


def _queue_doubts(root: Path, cfg: dict, cid: str, words: list[dict], duration_s: float) -> int:
    """Group adjacent low-confidence words into stretches, and flag long non-speech gaps."""
    added = 0
    min_conf = float(C.get(cfg, "review.min_word_conf", 0.6))
    stretches: list[list[dict]] = []
    cur: list[dict] = []
    for w in words:
        if w["conf"] < min_conf:
            if cur and w["i"] - cur[-1]["i"] <= 3:
                cur.append(w)
            else:
                if cur:
                    stretches.append(cur)
                cur = [w]
    if cur:
        stretches.append(cur)

    for st in stretches[:25]:
        lo, hi = st[0]["i"], st[-1]["i"]
        ctx_lo, ctx_hi = max(0, lo - 4), min(len(words), hi + 5)
        snippet = " ".join(w["w"] for w in words[ctx_lo:ctx_hi])
        avg_c = round(sum(w["conf"] for w in st) / len(st), 2)
        R.add(root, cfg=cfg, stage="transcribe", kind="low_conf_words", severity="low",
              clip=cid, words=[lo, hi], time_hint=TC.hms(st[0]["s"]),
              question=f"Low transcription confidence ({avg_c}) around {TC.hms(st[0]['s'])}: '{snippet}'. Looks right?",
              options=[
                  {"key": "a", "label": "Keep as transcribed (fix in captions if needed)", "default": True},
                  {"key": "b", "label": "Flag for manual check in Resolve"},
              ],
              evidence={"transcript": snippet, "avg_conf": avg_c},
              dedupe_key=f"lowconf:{cid}:{lo}")
        added += 1

    # Long non-speech stretches (>15s) that may be music/b-roll inside an A-roll clip
    gaps = []
    if words and words[0]["s"] > 15.0:
        gaps.append((0.0, words[0]["s"]))
    for a, b in zip(words, words[1:]):
        if b["s"] - a["e"] > 15.0:
            gaps.append((a["e"], b["s"]))
    if words and duration_s - words[-1]["e"] > 15.0:
        gaps.append((words[-1]["e"], duration_s))
    for gs, ge in gaps[:10]:
        R.add(root, cfg=cfg, stage="transcribe", kind="long_nonspeech", severity="low",
              clip=cid, time_hint=TC.hms(gs),
              question=f"{round(ge - gs, 1)}s non-speech stretch ({TC.hms(gs)}–{TC.hms(ge)}) in {cid}. Music/B-roll or dead air?",
              options=[
                  {"key": "a", "label": "Dead air / cut candidate", "default": True},
                  {"key": "b", "label": "Intentional music or visual sequence — keep"},
              ],
              evidence={"start_s": round(gs, 2), "end_s": round(ge, 2)},
              dedupe_key=f"nonspeech:{cid}:{int(gs)}")
        added += 1
    return added


def main(args):
    root = cli.root_of(args)
    cfg = C.load_project(root)
    P = C.Paths(root)
    lg = log.get("transcribe", root, quiet=args.json)
    cli.require_upstream(root, "transcribe", cfg, force=args.force)
    if not args.skip_preflight:
        cli.require_answers(root, "transcribe", cfg)
        cfg = C.load_project(root)

    tcfg = C.stage_cfg(cfg, "transcribe")
    backend = _choose_backend(args.backend or tcfg.get("backend", "auto"))
    model = args.model or tcfg.get("model", "large-v3")
    only = cli.only_set(args)

    all_clips = D.clips(root)
    targets = [c for c in all_clips.values()
               if c.get("has_audio") and c.get("role") not in ("music", "still")
               and (not only or c["id"] in only)]

    if not targets:
        if not args.dry_run:
            S.finish(root, "transcribe", outputs=[], skipped=True)
        return {"summary": "no clips with speech audio to transcribe (stage skipped)", "skipped": True}

    outputs: list[Path] = []
    done, skipped, review_added = [], [], 0
    manifest_data = D.manifest(root)
    by_id = {c["id"]: c for c in manifest_data.get("clips", [])}

    for c in targets:
        cid = c["id"]
        out_path = P.words(cid)
        outputs.append(out_path)
        if out_path.exists() and not args.force:
            skipped.append(cid)
            continue
        if args.dry_run:
            done.append(cid)
            continue

        src = D.media_path(root, c, cfg, for_timeline=False)
        if not src.exists():
            raise cli.Exit(cli.BLOCKED, summary=f"source media missing for {cid}: {src}",
                           next="reconnect drive or run scripts/relink_media.py")

        lang = (tcfg.get("language_per_clip") or {}).get(cid) or C.get(cfg, "brief.language")
        ram = _ram_gb()
        if backend == "mlx-whisper" and model == "large-v3" and ram is not None and ram <= 9.0:
            lg.warning("8 GB RAM detected: full fp16 large-v3 (~3.1 GB) may swap heavily. "
                       "For much faster runs use: --model distil-large-v3 (or --model large-v3-turbo / --model small / --model large-v3-4bit)")
        lg.info("transcribing %s (%.1f min) with %s (%s, lang=%s)",
                cid, float(c.get("duration_s") or 0) / 60.0, backend, model, lang or "auto")
        with tempfile.TemporaryDirectory(prefix="tx-") as td:
            wav = media.extract_wav(src, Path(td) / f"{cid}.wav", sr=16000)
            words, det_lang, used_model = _transcribe_with_retry(wav, backend, model, lang, lg)

        has_speech = len(words) > 0
        payload = {
            "schema_version": 1,
            "clip": cid,
            "language": det_lang or lang,
            "backend": backend,
            "model": used_model,
            "speech": has_speech,
            "duration_s": c.get("duration_s"),
            "speakers": [],
            "words": words,
        }
        io_atomic.write_json(out_path, payload)
        if cid in by_id:
            by_id[cid]["speech"] = has_speech
        if has_speech:
            review_added += _queue_doubts(root, cfg, cid, words, float(c.get("duration_s") or 0))
        done.append(cid)

    if not args.dry_run:
        io_atomic.write_json(P.manifest, manifest_data)
        # If speaker_from == 'clip', run merge_speakers automatically if clip_speakers set
        diarize_mode = tcfg.get("diarize")
        speaker_from = tcfg.get("speaker_from", "diarization")
        if speaker_from == "clip" and tcfg.get("clip_speakers"):
            subprocess.run([sys.executable, str(Path(__file__).parent / "merge_speakers.py"), "--root", str(root)], check=False)
        S.finish(root, "transcribe", outputs=outputs, extra={"backend": backend, "model": model})

    next_cmd = "uv run python scripts/diarize.py" if tcfg.get("diarize") in (True, "probe") else "uv run python scripts/status.py"
    return {
        "summary": f"transcribed {len(done)} clip(s), {len(skipped)} cached ({backend}/{model})",
        "backend": backend,
        "model": model,
        "transcribed": done,
        "cached": skipped,
        "review_added": review_added,
        "next": next_cmd,
    }


if __name__ == "__main__":
    ap = cli.parser(__doc__, stage="transcribe")
    ap.add_argument("--backend", choices=["auto", "mlx-whisper", "faster-whisper", "whisper.cpp"], default=None)
    ap.add_argument("--model", default=None, help="whisper model override (e.g. small, medium, large-v3)")
    ap.add_argument("--skip-preflight", action="store_true", help="bypass blocking preflight question check")
    cli.run(main, ap)
