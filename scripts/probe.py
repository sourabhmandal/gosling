"""ffprobe helper: returns the facts the timeline builder needs."""
import json, subprocess
from fractions import Fraction

def probe(path):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_streams", "-show_format", path])
    j = json.loads(out)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in j["streams"] if s["codec_type"] == "audio"), None)
    info = {"path": path, "duration_s": float(j["format"]["duration"]),
            "has_audio": a is not None, "has_video": v is not None}
    if v:
        fr = Fraction(v["r_frame_rate"])          # e.g. 30000/1001
        info.update(fps=float(fr), fps_num=fr.numerator, fps_den=fr.denominator,
                    width=v["width"], height=v["height"],
                    nb_frames=int(v.get("nb_frames") or round(info["duration_s"] * float(fr))))
    if a:
        info["sample_rate"] = int(a["sample_rate"])
        info["channels"] = int(a.get("channels", 2))
    return info
