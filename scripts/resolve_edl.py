"""Validate the LLM's edl.json and convert word indices -> integer frames.

usage: python scripts/resolve_edl.py project.json edl/edl.json -o edl/edl.resolved.json

Exit 0  = OK (resolved file written)
Exit 1  = problems; they are printed as a numbered list the agent can fix.
LLMs never do time math: everything below is deterministic.
"""
import argparse, json, os, sys
from fractions import Fraction
from jsonschema import Draft7Validator

sys.path.insert(0, os.path.dirname(__file__))
from probe import probe

PRE, POST = 0.06, 0.14      # seconds of handle before first / after last word
MIN_CUT_F = 8               # reject cuts shorter than this many frames

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project"); ap.add_argument("edl")
    ap.add_argument("-o", "--out", default="edl/edl.resolved.json")
    ap.add_argument("--schema", default="schema/edl.schema.json")
    a = ap.parse_args()

    proj = json.load(open(a.project))
    edl = json.load(open(a.edl))
    errors, warns = [], []

    # ---- 1. structural validation
    for e in sorted(Draft7Validator(json.load(open(a.schema))).iter_errors(edl),
                    key=lambda e: list(e.path)):
        errors.append(f"schema: /{'/'.join(map(str, e.path))}: {e.message}")
    if errors:
        return report(errors, warns)

    fps_fr = Fraction(str(proj["fps"]))          # accepts 25, 24, "30000/1001"
    fps = float(fps_fr)
    f = lambda sec: round(sec * fps)             # the ONLY seconds->frames conversion

    # ---- 2. load sources
    words, info = {}, {}
    def need(src, kind):
        if src not in proj["sources"]:
            errors.append(f"unknown {kind} source '{src}' (known: {list(proj['sources'])})")
            return False
        if src not in info:
            info[src] = probe(proj["sources"][src])
            if abs(info[src]["fps"] - fps) > 0.01:
                errors.append(f"{src}: fps {info[src]['fps']:.3f} != project fps {fps:.3f}. "
                              f"Conform first: ffmpeg -i in -r {proj['fps']} ...")
        return True
    def W(src):
        if src not in words:
            words[src] = json.load(open(f"03_analysis/{src}.words.json"))["words"]
        return words[src]

    # ---- 3. cuts -> frame ranges
    cuts, tl = [], 0
    for n, c in enumerate(edl["cuts"]):
        s, i, o = c["src"], c["in_word"], c["out_word"]
        if not need(s, f"cuts[{n}]"): continue
        ws = W(s)
        if i > o: errors.append(f"cuts[{n}]: in_word {i} > out_word {o}"); continue
        if o >= len(ws): errors.append(f"cuts[{n}]: out_word {o} >= word count {len(ws)} in {s}"); continue
        lo = (ws[i-1]["e"] + ws[i]["s"]) / 2 if i > 0 else 0.0              # never swallow a neighbour word
        hi = (ws[o]["e"] + ws[o+1]["s"]) / 2 if o+1 < len(ws) else info[s]["duration_s"]
        start = max(ws[i]["s"] - PRE, lo)
        end = min(ws[o]["e"] + POST, hi)
        sf, ef = f(start), min(f(end), info[s]["nb_frames"])
        if ef - sf < MIN_CUT_F:
            errors.append(f"cuts[{n}] ({s} {i}-{o}) is only {ef-sf} frames"); continue
        text = " ".join(w["w"] for w in ws[i:o+1])
        cuts.append(dict(idx=n, src=s, in_word=i, out_word=o, src_in_f=sf, dur_f=ef-sf,
                         tl_start_f=tl, note=c.get("note", ""), text=text))
        tl += ef - sf

    # overlap check (same source, same words used twice)
    by_src = {}
    for c in cuts: by_src.setdefault(c["src"], []).append(c)
    for s, cs in by_src.items():
        cs = sorted(cs, key=lambda c: c["in_word"])
        for p, q in zip(cs, cs[1:]):
            if q["in_word"] <= p["out_word"]:
                errors.append(f"cuts[{p['idx']}] and cuts[{q['idx']}] overlap in {s} "
                              f"(words {p['in_word']}-{p['out_word']} vs {q['in_word']}-{q['out_word']})")

    def to_tl(src, word, what):
        """timeline frame at which source word `word` is heard, or None if it was cut."""
        for c in cuts:
            if c["src"] == src and c["in_word"] <= word <= c["out_word"]:
                off = f(W(src)[word]["s"]) - c["src_in_f"]
                return c["tl_start_f"] + max(0, off)
        errors.append(f"{what}: word {word} of {src} is not inside any kept cut")

    # ---- 4. b-roll
    broll, last_end = [], -1
    for n, b in enumerate(sorted(edl.get("broll", []), key=lambda b: (b["src"], b["at_word"]))):
        if not need(b["clip"], f"broll[{n}]"): continue
        t = to_tl(b["src"], b["at_word"], f"broll[{n}]")
        if t is None: continue
        d, cin = f(b["dur_s"]), f(b.get("clip_in_s", 0))
        if cin + d > info[b["clip"]]["nb_frames"]:
            errors.append(f"broll[{n}]: {b['clip']} too short for in={cin} dur={d} frames"); continue
        broll.append(dict(clip=b["clip"], tl_start_f=t, dur_f=d, src_in_f=cin,
                          reason=b.get("reason", "")))
    broll.sort(key=lambda b: b["tl_start_f"])
    for p, q in zip(broll, broll[1:]):
        if q["tl_start_f"] < p["tl_start_f"] + p["dur_f"]:
            errors.append(f"b-roll overlap at timeline frame {q['tl_start_f']}")
    for b in broll:
        if b["tl_start_f"] + b["dur_f"] > tl:
            b["dur_f"] = tl - b["tl_start_f"]; warns.append("b-roll trimmed at timeline end")

    # ---- 5. markers
    markers = []
    for n, c in enumerate(edl.get("chapters", [])):
        t = to_tl(c["src"], c["at_word"], f"chapters[{n}]")
        if t is not None: markers.append(dict(kind="chapter", tl_f=t, title=c["title"]))
    for n, g in enumerate(edl.get("graphics", [])):
        t = to_tl(g["src"], g["at_word"], f"graphics[{n}]")
        if t is not None:
            markers.append(dict(kind="graphic", tl_f=t, dur_f=f(g.get("dur_s", 3)),
                                title=f"{g['template']}: {g['text']}"))

    for c in cuts:
        if c["dur_f"] < fps: warns.append(f"cuts[{c['idx']}] under 1 s: '{c['text']}'")
    if errors: return report(errors, warns)

    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    json.dump(dict(fps=proj["fps"], total_f=tl, cuts=cuts, broll=broll, markers=markers,
                   title=edl.get("title", proj.get("name", "timeline"))),
              open(a.out, "w"), indent=1)
    print(f"OK  {len(cuts)} cuts, {len(broll)} b-roll, {len(markers)} markers, "
          f"{tl} frames = {tl/fps:.1f}s -> {a.out}")
    for w in warns: print("warning:", w)
    return 0

def report(errors, warns):
    print(f"{len(errors)} PROBLEM(S) - fix edl.json and re-run:")
    for i, e in enumerate(errors, 1): print(f"  {i}. {e}")
    for w in warns: print("warning:", w)
    return 1

if __name__ == "__main__":
    sys.exit(main())
