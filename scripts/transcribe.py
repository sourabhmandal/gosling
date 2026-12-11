import json, logging, pathlib, time
from faster_whisper import WhisperModel

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
t0 = time.monotonic()

logging.info("Loading Whisper model 'large-v3' on mps (compute_type=auto)...")
model = WhisperModel("large-v3", device="mps", compute_type="auto")
logging.info("Model ready (%s/%s) in %.1fs", model.model.device, model.model.compute_type, time.monotonic() - t0)

sources = sorted(pathlib.Path("01_raw").glob("A*.*"))      # A-roll only
logging.info("Found %d A-roll file(s) in 01_raw/: %s", len(sources), [p.name for p in sources])

words = []
for idx, src in enumerate(sources, 1):
    ts = time.monotonic()
    logging.info("[%d/%d] Transcribing %s...", idx, len(sources), src.name)
    segs, info = model.transcribe(str(src), word_timestamps=True, vad_filter=True)
    logging.info("  Detected %s (%.0f%%), duration %.1fs (after VAD: %.1fs)",
                 info.language, info.language_probability * 100, info.duration, info.duration_after_vad)
    start_words = len(words)
    for s in segs:
        logging.info("  [%6.1fs -> %6.1fs] %s", s.start, s.end, s.text.strip())
        for w in s.words:
            words.append({"i": len(words), "src": src.name,
                          "w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3)})
    logging.info("[%d/%d] Finished %s: %d words in %.1fs",
                 idx, len(sources), src.name, len(words) - start_words, time.monotonic() - ts)

pathlib.Path("03_analysis").mkdir(exist_ok=True)
logging.info("Writing 03_analysis/words.json (%d total words)...", len(words))
json.dump(words, open("03_analysis/words.json", "w"))

# Compact view for the LLM: one line per phrase, each word tagged with its index
logging.info("Building phrase view...")
lines, cur = [], []
def flush():
    if cur:
        t = cur[0]["s"]
        lines.append(f'{cur[0]["src"]} {int(t//60):02d}:{t%60:04.1f} | ' +
                     " ".join(f'{w["i"]}:{w["w"]}' for w in cur))
        cur.clear()
for w in words:
    if cur and (w["src"] != cur[-1]["src"] or w["s"] - cur[-1]["e"] > 0.6 or len(cur) >= 20):
        flush()
    cur.append(w)
flush()
logging.info("Writing 03_analysis/transcript_view.txt (%d lines)...", len(lines))
open("03_analysis/transcript_view.txt", "w").write("\n".join(lines))
logging.info("Done in %.1fs.", time.monotonic() - t0)