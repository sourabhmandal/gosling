"""Environment doctor for macOS: checks tools, Apple Silicon backends, disk space,
HF_TOKEN (only if diarization may be needed), and runs a 1-frame HyperFrames alpha test render.

Never installs anything silently; missing tools print exact `brew install ...` / `npm ci` commands.
"""
from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, io_atomic, media


def _version(cmd: list[str]) -> str | None:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        if p.returncode == 0:
            line = (p.stdout or p.stderr or "").strip().splitlines()
            return line[0][:120] if line else "ok"
    except Exception:
        pass
    return None


def _has_py(mod: str) -> bool:
    try:
        return importlib.util.find_spec(mod) is not None
    except ModuleNotFoundError:
        return False


def _estimate_proxy_gb(root: Path, cfg: dict) -> tuple[float, int]:
    raw = C.Paths(root).raw
    if not raw.exists():
        return 0.0, 0
    total_bytes = 0
    count = 0
    video_exts = {".mov", ".mp4", ".mxf", ".mkv", ".avi", ".m4v", ".webm"}
    for p in raw.rglob("*"):
        if p.is_file() and "_support" not in p.parts and p.suffix.lower() in video_exts:
            total_bytes += p.stat().st_size
            count += 1
    # 720p H.264 proxy is conservatively ~25% of raw size (min 0.05 GB if files exist)
    est = max(0.05, (total_bytes / (1 << 30)) * 0.25) if count else 0.0
    return round(est, 2), count


def _test_hyperframes_alpha(hf_dir: Path, dry_run: bool) -> dict[str, Any]:
    """Run a 1-frame HyperFrames MOV render to confirm CLI flags and alpha channel support."""
    pkg = hf_dir / "package.json"
    hf_bin = hf_dir / "node_modules" / ".bin" / "hyperframes"
    if not pkg.exists():
        return {"ok": False, "status": "no_templates", "hint": f"missing {pkg}"}
    if not hf_bin.exists():
        return {
            "ok": False,
            "status": "not_installed",
            "alpha_supported": None,
            "hint": f"cd '{hf_dir}' && npm install",
        }
    if dry_run:
        return {"ok": True, "status": "skipped_dry_run", "alpha_supported": None}

    with tempfile.TemporaryDirectory(prefix="hf-doctor-") as td:
        tdir = Path(td)
        html = """<!doctype html><html><head><meta charset="utf-8"><style>
        html,body{margin:0;padding:0;width:320px;height:180px;background:transparent;overflow:hidden}
        #root{width:320px;height:180px;display:flex;align-items:center;justify-content:center}
        .box{width:120px;height:60px;background:#FF5A1F;border-radius:8px}
        </style></head><body>
        <div id="root" data-composition-id="doctor" data-width="320" data-height="180" data-start="0" data-duration="0.1">
          <div class="box"></div>
        </div></body></html>"""
        (tdir / "index.html").write_text(html, encoding="utf-8")
        out_mov = tdir / "test.mov"
        cmd = [str(hf_bin), "render", str(tdir), "--format", "mov", "--fps", "30", "--output", str(out_mov)]
        try:
            p = subprocess.run(cmd, cwd=hf_dir, capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            return {"ok": False, "status": "timeout", "alpha_supported": False,
                    "hint": "HyperFrames render timed out (check macOS Gatekeeper / Chromium download)"}
        if p.returncode != 0 or not out_mov.exists():
            return {
                "ok": False,
                "status": "render_failed",
                "alpha_supported": False,
                "stderr": (p.stderr or p.stdout or "")[-600:],
                "hint": "Check HyperFrames CLI flags or macOS Gatekeeper prompt on first run.",
            }
        # Inspect pixel format via ffprobe to verify alpha channel (yuva / rgba / argb / bgra / prores 4444)
        try:
            info = media.ffprobe(out_mov)
            v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
            pix = v.get("pix_fmt", "")
            codec = v.get("codec_name", "")
            has_alpha = any(tok in pix for tok in ("a", "rgba", "argb", "bgra", "yuva", "gbrap"))
            return {"ok": True, "status": "tested", "alpha_supported": has_alpha,
                    "pix_fmt": pix, "codec": codec}
        except Exception as e:
            return {"ok": True, "status": "tested_no_probe", "alpha_supported": False, "error": str(e)}


def main(args):
    root = cli.root_of(args)
    has_project = C.Paths(root).project.exists()
    cfg = C.load_project(root) if has_project else C.template_project()

    checks: dict[str, Any] = {}
    missing_brew: list[str] = []
    warnings: list[str] = []

    # 1. OS & architecture
    arch = platform.machine()
    checks["platform"] = {
        "os": platform.system(),
        "arch": arch,
        "apple_silicon": media.IS_APPLE_SILICON,
        "recommended_transcribe_backend": "mlx-whisper" if media.IS_APPLE_SILICON else "faster-whisper",
        "recommended_proxy_encoder": "h264_videotoolbox" if (media.IS_MAC and media.has_encoder("h264_videotoolbox")) else "libx264",
    }

    # 2. Core CLI binaries
    for tool, brew_pkg, ver_args in [
        ("ffmpeg", "ffmpeg", ["-version"]),
        ("ffprobe", "ffmpeg", ["-version"]),
        ("uv", "uv", ["--version"]),
        ("node", "node", ["--version"]),
        ("npx", "node", ["--version"]),
    ]:
        path = media.which(tool)
        ver = _version([path, *ver_args]) if path else None
        checks[tool] = {"ok": bool(path), "path": path, "version": ver}
        if not path and brew_pkg not in missing_brew:
            missing_brew.append(brew_pkg)

    # 3. Python backends & optional extras
    checks["python_backends"] = {
        "mlx_whisper": _has_py("mlx_whisper"),
        "faster_whisper": _has_py("faster_whisper"),
        "whisper_cpp_cli": bool(media.which("whisper-cli") or media.which("whisper-cpp")),
        "opentimelineio": _has_py("opentimelineio"),
        "scenedetect": _has_py("scenedetect"),
        "pillow": _has_py("PIL"),
        "pyannote_optional": _has_py("pyannote.audio"),
        "librosa_optional": _has_py("librosa"),
        "clip_optional": _has_py("sentence_transformers"),
        "mcp_optional": _has_py("mcp"),
    }
    if not (checks["python_backends"]["mlx_whisper"] or checks["python_backends"]["faster_whisper"] or checks["python_backends"]["whisper_cpp_cli"]):
        warnings.append("No transcription backend found. Run: uv sync")

    # 4. Whisper model cache state
    hf_cache = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub"
    cached_whisper = [p.name for p in hf_cache.glob("*whisper*")] if hf_cache.exists() else []
    checks["models"] = {
        "configured_model": C.get(cfg, "stages.transcribe.model", "large-v3"),
        "cached_whisper_dirs": cached_whisper[:10],
        "first_run_download_needed": len(cached_whisper) == 0,
    }

    # 5. Disk space vs estimated proxy size
    usage = shutil.disk_usage(root if root.exists() else Path.cwd())
    free_gb = round(usage.free / (1 << 30), 2)
    est_proxy_gb, raw_video_count = _estimate_proxy_gb(root, cfg)
    disk_ok = free_gb > max(2.0, est_proxy_gb * 2.5)
    checks["disk"] = {
        "ok": disk_ok,
        "free_gb": free_gb,
        "raw_video_count": raw_video_count,
        "estimated_proxy_gb": est_proxy_gb,
    }
    if not disk_ok:
        warnings.append(f"Low disk space: {free_gb} GB free vs ~{est_proxy_gb} GB estimated proxies. Consider setting stages.ingest.make_proxies=false.")

    # 6. HF_TOKEN only if diarization may be needed
    diarize = C.get(cfg, "stages.transcribe.diarize")
    hf_env = C.get(cfg, "stages.transcribe.hf_token_env", "HF_TOKEN")
    hf_set = bool(os.environ.get(hf_env))
    if diarize in (True, "probe"):
        checks["hf_token"] = {"needed": True, "env": hf_env, "ok": hf_set}
        if not hf_set:
            warnings.append(f"Diarization is enabled but ${hf_env} is not set in the environment.")
    else:
        checks["hf_token"] = {"needed": False, "env": hf_env, "set": hf_set, "ok": True}

    # 7. HyperFrames check (and optional 1-frame alpha test)
    hf_dir = C.Paths(root).templates_hf
    if args.test_hyperframes:
        hf_res = _test_hyperframes_alpha(hf_dir, args.dry_run)
        checks["hyperframes"] = hf_res
        if hf_res.get("status") == "tested" and has_project and not args.dry_run:
            mode = "alpha" if hf_res.get("alpha_supported") else C.get(cfg, "stages.graphics.alpha_fallback", "chroma_key")
            C.set_(cfg, "stages.graphics.alpha_mode", mode)
            C.save_project(root, cfg)
            hf_res["saved_alpha_mode"] = mode
    else:
        hf_bin = hf_dir / "node_modules" / ".bin" / "hyperframes"
        checks["hyperframes"] = {
            "ok": hf_bin.exists(),
            "installed": hf_bin.exists(),
            "alpha_mode": C.get(cfg, "stages.graphics.alpha_mode"),
            "hint": None if hf_bin.exists() else f"cd '{hf_dir}' && npm install  (then re-run doctor.py --test-hyperframes)",
            "gatekeeper_note": "First run of Node/HyperFrames on macOS may trigger a Gatekeeper prompt.",
        }

    # Record doctor timestamp if project exists
    if has_project and not args.dry_run:
        cfg = C.load_project(root)
        cfg.setdefault("status", {})["_doctor"] = {
            "ok": len(missing_brew) == 0 and disk_ok,
            "at": io_atomic.timestamp(),
            "apple_silicon": media.IS_APPLE_SILICON,
        }
        C.save_project(root, cfg)

    install_cmd = f"brew install {' '.join(missing_brew)}" if missing_brew else None
    ok = len(missing_brew) == 0 and disk_ok
    if install_cmd:
        warnings.insert(0, f"Missing required tools. Install with: {install_cmd}")

    return {
        "_code": cli.OK if ok else cli.BLOCKED,
        "ok": ok,
        "summary": "environment ready" if ok else f"missing dependencies: {', '.join(missing_brew) or 'disk space'}",
        "install_cmd": install_cmd,
        "checks": checks,
        "warnings": warnings,
    }


if __name__ == "__main__":
    ap = cli.parser(__doc__, stage="doctor")
    ap.add_argument("--test-hyperframes", action="store_true",
                    help="run a 1-frame HyperFrames test render to verify CLI and alpha export")
    cli.run(main, ap)
