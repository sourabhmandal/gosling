"""Time math. The LLM never does this; scripts do.

All frame numbers are integers on the project grid. fps may be fractional (29.97 = 30000/1001).
"""
from __future__ import annotations

import math
from fractions import Fraction

_NTSC = {23.976: Fraction(24000, 1001), 29.97: Fraction(30000, 1001),
         59.94: Fraction(60000, 1001), 47.952: Fraction(48000, 1001), 119.88: Fraction(120000, 1001)}


def parse_fps(v: str | float | int | Fraction) -> Fraction:
    """'30000/1001', '29.97', 29.97, 30 -> Fraction. Snaps near-NTSC floats to the exact ratio."""
    if isinstance(v, Fraction):
        return v
    if isinstance(v, str) and "/" in v:
        n, d = v.split("/", 1)
        if float(d) == 0:
            return Fraction(0)
        f = Fraction(int(float(n)), int(float(d)))
    else:
        f = Fraction(str(v))
    for k, exact in _NTSC.items():
        if abs(float(f) - k) < 0.01:
            return exact
    if abs(float(f) - round(float(f))) < 0.001:
        return Fraction(round(float(f)))
    return f


def fps_label(fps: Fraction | float | str) -> str:
    f = float(parse_fps(fps))
    return f"{f:.3f}".rstrip("0").rstrip(".")


def s2f(seconds: float, fps: Fraction | float) -> int:
    """Seconds -> nearest frame index on the grid."""
    return int(round(seconds * float(fps)))


def s2f_floor(seconds: float, fps: Fraction | float) -> int:
    return int(math.floor(seconds * float(fps) + 1e-9))


def s2f_ceil(seconds: float, fps: Fraction | float) -> int:
    return int(math.ceil(seconds * float(fps) - 1e-9))


def f2s(frames: int, fps: Fraction | float) -> float:
    return frames / float(fps)


def snap(seconds: float, fps: Fraction | float) -> float:
    return f2s(s2f(seconds, fps), fps)


def tc(frames: int, fps: Fraction | float, start_hours: int = 0) -> str:
    """Frames -> HH:MM:SS:FF (non-drop; Resolve accepts NDF for 29.97 timelines)."""
    nominal = round(float(fps))
    frames = int(frames) + start_hours * 3600 * nominal
    ff = frames % nominal
    total_s = frames // nominal
    return f"{total_s // 3600:02d}:{(total_s // 60) % 60:02d}:{total_s % 60:02d}:{ff:02d}"


def hms(seconds: float) -> str:
    """Seconds -> HH:MM:SS (for human-facing time hints)."""
    s = int(seconds)
    return f"{s // 3600:02d}:{(s // 60) % 60:02d}:{s % 60:02d}"


def srt_time(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    return f"{ms // 3600000:02d}:{(ms // 60000) % 60:02d}:{(ms // 1000) % 60:02d},{ms % 1000:03d}"
