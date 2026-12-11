import json, sys, pathlib
from jsonschema import validate, ValidationError

FPS = float(sys.argv[1]) if len(sys.argv) > 1 else 30.0   # match your footage (e.g. 23.976)
HANDLE = 3                                                  # frames
words = json.load(open("analysis/words.json"))
edl = json.load(open("edl/edl.json"))
errs = []

try:
    validate(edl, json.load(open("tools/edl.schema.json")))
except ValidationError as e:
    sys.exit(f"SCHEMA: {e.message} at {list(e.path)}")

f = lambda t: round(t * FPS)
used, tl, resolved_cuts = set(), 0, []

for n, c in enumerate(edl["cuts"]):
    a, b = c["in_words"]
    if not (0 <= a <= b < len(words)):
        errs.append(f"cut {n}: word range {a}-{b} out of bounds (0-{len(words)-1})"); continue
    if words[a]["src"] != c["src"] or words[b]["src"] != c["src"]:
        errs.append(f"cut {n}: words {a}-{b} do not belong to {c['src']}"); continue
    if any(words[i]["src"] != c["src"] for i in range(a, b + 1)):
        errs.append(f"cut {n}: range spans multiple source files"); continue
    dup = used & set(range(a, b + 1))
    if dup:
        errs.append(f"cut {n}: words {min(dup)}-{max(dup)} already used by an earlier cut"); continue
    used |= set(range(a, b + 1))

    # handles, but never bleed into the neighbouring word
    h = HANDLE / FPS
    prev_e = words[a-1]["e"] if a > 0 and words[a-1]["src"] == c["src"] else 0
    next_s = words[b+1]["s"] if b+1 < len(words) and words[b+1]["src"] == c["src"] else 1e9
    t_in = max(words[a]["s"] - h, (words[a]["s"] + prev_e) / 2 if prev_e else 0)
    t_out = min(words[b]["e"] + h, (words[b]["e"] + next_s) / 2)
    in_f, out_f = f(t_in), f(t_out)
    dur = out_f - in_f
    resolved_cuts.append({**c, "in_f": in_f, "out_f": out_f, "tl_start": tl, "tl_dur": dur,
                          "_t_in": t_in})
    tl += dur

def locate(w):
    for c in resolved_cuts:
        a, b = c["in_words"]
        if a <= w <= b:
            return c["tl_start"] + f(words[w]["s"] - c["_t_in"])
    return None

broll, gfx = [], []
for n, x in enumerate(edl.get("broll", [])):
    p = locate(x["at_word"])
    if p is None: errs.append(f"broll {n}: at_word {x['at_word']} is not inside any kept cut"); continue
    if not pathlib.Path("raw", x["clip"]).exists(): errs.append(f"broll {n}: raw/{x['clip']} not found"); continue
    broll.append({**x, "tl_frame": p, "dur_f": f(x["dur_s"])})
for n, x in enumerate(edl.get("graphics", [])):
    p = locate(x["at_word"])
    if p is None: errs.append(f"graphics {n}: at_word {x['at_word']} is not inside any kept cut"); continue
    gfx.append({**x, "tl_frame": p})

if errs:
    sys.exit("EDL INVALID:\n" + "\n".join(errs))

for c in resolved_cuts: c.pop("_t_in")
json.dump({"fps": FPS, "total_frames": tl, "cuts": resolved_cuts, "broll": broll, "graphics": gfx},
          open("edl/edl_resolved.json", "w"), indent=1)
print(f"OK: {len(resolved_cuts)} cuts, {tl/FPS:.1f}s, {len(broll)} b-roll, {len(gfx)} graphics")