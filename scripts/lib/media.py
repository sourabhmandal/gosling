"""ffprobe / ffmpeg helpers. All paths go through subprocess arg lists (no shell), so spaces and
Unicode in paths are safe. Long jobs are wrapped in `caffeinate -i` on macOS so sleep can't kill them."""
from __future__ import annotations

import json
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .timecode import parse_fps

IS_MAC = platform.system() == "Darwin"
IS_APPLE_SILICON = IS_MAC and platform.machine() == "arm64"


def which(name: str) -> str | None:
    return shutil.which(name)


def caffeinated(cmd: list[str]) -> list[str]:
    return (["caffeinate", "-i", *cmd] if IS_MAC and which("caffeinate") else cmd)


def run(cmd: list[str], *, check: bool = True, keep_awake: bool = False, timeout: float | None = None,
        capture: bool = True) -> subprocess.CompletedProcess:
    full = caffeinated(cmd) if keep_awake else cmd
    p = subprocess.run(full, capture_output=capture, text=True, timeout=timeout)
    if check and p.returncode != 0:
        tail = (p.stderr or "")[-2000:]
        raise RuntimeError(f"command failed ({p.returncode}): {' '.join(cmd[:6])} ...\n{tail}")
    return p


def ffprobe(path: str | Path) -> dict[str, Any]:
    p = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)])
    return json.loads(p.stdout or "{}")


def probe_summary(path: str | Path) -> dict[str, Any]:
    """Normalised facts about a media file (see schemas.ManifestClip)."""
    info = ffprobe(path)
    fmt = info.get("format", {})
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    tc_stream = next(((s.get("tags") or {}).get("timecode") for s in streams if (s.get("tags") or {}).get("timecode")), None)
    out: dict[str, Any] = {
        "duration_s": float(fmt.get("duration") or (v or a or {}).get("duration") or 0),
        "has_video": v is not None, "has_audio": a is not None,
        "audio_channels": int(a.get("channels", 0)) if a else 0,
        "creation_time": (fmt.get("tags") or {}).get("creation_time"),
        "timecode": (fmt.get("tags") or {}).get("timecode") or tc_stream,
        "format_name": fmt.get("format_name"),
    }
    if v:
        r = parse_fps(v.get("r_frame_rate", "0/1"))
        avg = parse_fps(v.get("avg_frame_rate", "0/1")) if v.get("avg_frame_rate", "0/0") != "0/0" else r
        fps = avg if float(avg) > 0 else r
        rot = 0
        tags = v.get("tags") or {}
        if "rotate" in tags:
            rot = int(float(tags["rotate"]))
        for sd in v.get("side_data_list", []) or []:
            if "rotation" in sd:
                rot = int(float(sd["rotation"]))
        is_still = (v.get("codec_name") in ("png", "mjpeg", "bmp", "tiff", "webp", "gif")
                    and (out["duration_s"] < 0.1 or fmt.get("format_name", "").endswith("_pipe")))
        out.update({
            "fps": f"{fps.numerator}/{fps.denominator}", "fps_float": round(float(fps), 3),
            # VFR: nominal vs average rate disagree by >0.5 % (phones, screen recorders)
            "vfr": bool(float(r) > 0 and float(avg) > 0 and abs(float(r) - float(avg)) / float(r) > 0.005),
            "width": int(v.get("width", 0)), "height": int(v.get("height", 0)),
            "codec": v.get("codec_name"), "rotation": rot % 360,
            "nb_frames": int(v["nb_frames"]) if str(v.get("nb_frames", "")).isdigit() else
            int(round(out["duration_s"] * float(fps))) if float(fps) > 0 else None,
            "timecode": out["timecode"] or tags.get("timecode"),
            "is_still": is_still,
        })
    return out


def extract_wav(src: str | Path, dst: str | Path, sr: int = 16000, start: float | None = None,
                dur: float | None = None) -> Path:
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error"]
    if start is not None:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(src)]
    if dur is not None:
        cmd += ["-t", f"{dur:.3f}"]
    cmd += ["-vn", "-ac", "1", "-ar", str(sr), "-c:a", "pcm_s16le", str(dst)]
    run(cmd, keep_awake=True)
    return Path(dst)


def frame_at(src: str | Path, t: float, dst: str | Path, height: int = 180) -> Path:
    run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", str(src),
         "-frames:v", "1", "-vf", f"scale=-2:{height}", "-strict", "unofficial", "-q:v", "4", str(dst)])
    return Path(dst)


def has_encoder(name: str) -> bool:
    p = run(["ffmpeg", "-hide_banner", "-encoders"], check=False)
    return name in (p.stdout or "")
