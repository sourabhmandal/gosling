"""Turn word JSON into the compact, index-tagged transcript the LLM reads.
usage: python scripts/make_context.py project.json > 03_analysis/context.txt
Format:   so[132] today[133] we're[134] ... <pause 1.2s> ...
"""
import json, sys

proj = json.load(open(sys.argv[1]))
PAUSE = 0.6      # show pauses longer than this
for src in proj.get("aroll", []):
    d = json.load(open(f"03_analysis/{src}.words.json"))
    ws = d["words"]
    print(f"\n=== SOURCE {src}  ({len(ws)} words, {ws[-1]['e']:.1f}s) ===")
    line, prev_e = [], 0.0
    for w in ws:
        gap = w["s"] - prev_e
        if gap > PAUSE:
            line.append(f"\n<pause {gap:.1f}s @{prev_e:.1f}s>\n")
        line.append(f"{w['w']}[{w['i']}]")
        prev_e = w["e"]
    print(" ".join(line))
