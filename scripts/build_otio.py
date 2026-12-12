"""edl.resolved.json -> OTIO + FCP7 XML + FCPXML + CMX3600 EDL  (all pointing at ORIGINAL media)

usage: python scripts/build_otio.py project.json 05_edl_xml/edl.resolved.json -o 05_edl_xml/timeline
"""
import argparse, json, os, sys
from fractions import Fraction
from pathlib import Path
import opentimelineio as otio
from opentimelineio.opentime import RationalTime, TimeRange

sys.path.insert(0, os.path.dirname(__file__))
from probe import probe

ap = argparse.ArgumentParser()
ap.add_argument("project"); ap.add_argument("resolved")
ap.add_argument("-o", "--out", default="05_edl_xml/timeline")
ap.add_argument("--start-tc-hours", type=int, default=1, help="Resolve default is 01:00:00:00")
a = ap.parse_args()

proj, R = json.load(open(a.project)), json.load(open(a.resolved))
rate = float(Fraction(str(R["fps"])))
rt = lambda fr: RationalTime(fr, rate)
tr = lambda s, d: TimeRange(rt(s), rt(d))

_probe = {}
def media(src):
    """One ExternalReference per use, absolute file:// URL to the ORIGINAL file."""
    if src not in _probe: _probe[src] = probe(proj["sources"][src])
    p = _probe[src]
    return otio.schema.ExternalReference(
        target_url=Path(p["path"]).resolve().as_uri(),
        available_range=tr(0, p["nb_frames"]))

tl = otio.schema.Timeline(name=R["title"],
                          global_start_time=rt(round(3600 * rate * a.start_tc_hours)))
V = otio.schema.TrackKind
v1 = otio.schema.Track(name="V1 A-roll", kind=V.Video)
v2 = otio.schema.Track(name="V2 B-roll", kind=V.Video)
a1 = otio.schema.Track(name="A1 Dialogue", kind=V.Audio)
tl.tracks.extend([v1, v2, a1])

# --- A-roll: identical video + audio clips, same source range, so they stay in sync
for c in R["cuts"]:
    name = f"{c['src']} #{c['idx']}"
    meta = {"edl": {"text": c["text"], "note": c["note"], "src_words": [c["in_word"], c["out_word"]]}}
    for track in (v1, a1):
        clip = otio.schema.Clip(name=name, media_reference=media(c["src"]),
                                source_range=tr(c["src_in_f"], c["dur_f"]), metadata=meta)
        track.append(clip)

# --- B-roll on V2: Gap, Clip, Gap, Clip ...  (A-roll audio continues underneath)
cursor = 0
for b in R["broll"]:
    if b["tl_start_f"] > cursor:
        v2.append(otio.schema.Gap(source_range=tr(0, b["tl_start_f"] - cursor)))
    v2.append(otio.schema.Clip(name=b["clip"], media_reference=media(b["clip"]),
                               source_range=tr(b["src_in_f"], b["dur_f"]),
                               metadata={"edl": {"reason": b["reason"]}}))
    cursor = b["tl_start_f"] + b["dur_f"]

# --- Markers: chapters (green), graphics placeholders (purple)
colors = {"chapter": otio.schema.MarkerColor.GREEN, "graphic": otio.schema.MarkerColor.PURPLE}
for m in R["markers"]:
    tl.tracks.markers.append(otio.schema.Marker(
        name=m["title"], color=colors[m["kind"]],
        marked_range=tr(m["tl_f"], max(1, m.get("dur_f", 1)))))

# --- Write every format
base = a.out; os.makedirs(os.path.dirname(base) or ".", exist_ok=True)
outputs = {"otio_json": ".otio", "fcp_xml": ".xml", "fcpx_xml": ".fcpxml", "cmx_3600": ".edl"}  # .fcpxml is experimental: OTIO's FCPX adapter is limited; prefer the .xml
for adapter, ext in outputs.items():
    try:
        obj = tl
        if adapter == "cmx_3600":                   # EDL = one video track only: use A-roll cut
            obj = otio.schema.Timeline(name=tl.name, global_start_time=tl.global_start_time)
            obj.tracks.append(v1.clone())
        otio.adapters.write_to_file(obj, base + ext, adapter_name=adapter)
        print(f"wrote {base+ext}")
    except Exception as e:                          # one bad adapter must not kill the rest
        print(f"!! {adapter} failed: {type(e).__name__}: {e}")

# --- Self-check: reload and assert before you ever open Resolve
chk = otio.adapters.read_from_file(base + ".otio")
assert chk.duration().value == R["total_f"], (chk.duration(), R["total_f"])
for c in chk.find_clips():
    path = c.media_reference.target_url.replace("file://", "")
    assert os.path.exists(path), f"missing media: {path}"
print(f"self-check OK: {len(list(chk.find_clips()))} clips, "
      f"{chk.duration().to_timecode()} @ {rate:.3f}fps")
