"""Word-level transcript -> 03_analysis/<SRC>.words.json
usage: python scripts/transcribe.py project.json [--model small.en] [--lang en]
(requires: pip install faster-whisper)"""
import argparse, json, os
from faster_whisper import WhisperModel

ap = argparse.ArgumentParser()
ap.add_argument("project")
ap.add_argument("--model", default="small.en")
ap.add_argument("--lang", default=None)
args = ap.parse_args()

proj = json.load(open(args.project))
model = WhisperModel(args.model, device="mps", compute_type="auto")
os.makedirs("03_analysis", exist_ok=True)
for src in proj.get("aroll", []):
    path = proj["sources"][src]
    segs, info = model.transcribe(path, word_timestamps=True, vad_filter=True,
                                  language=args.lang, condition_on_previous_text=False)
    words = []
    for seg in segs:
        for w in seg.words:
            words.append({"i": len(words), "w": w.word.strip(),
                          "s": round(w.start, 3), "e": round(w.end, 3)})
    json.dump({"src": src, "path": path, "words": words},
              open(f"03_analysis/{src}.words.json", "w"), indent=1)
    print(src, len(words), "words")
