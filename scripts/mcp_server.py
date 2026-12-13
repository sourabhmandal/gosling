"""Optional thin FastMCP local stdio wrapper (`editor-tools`) exposing the pipeline scripts as MCP tools.

Adds zero new logic — every tool simply invokes the corresponding script with `--json` and returns its JSON result.
Requires optional extra: `uv sync --extra mcp`
Run: `uv run python scripts/mcp_server.py`
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent


def _call_script(script: str, args: list[str]) -> dict[str, Any]:
    cmd = [sys.executable, str(SCRIPTS_DIR / script), *args, "--json"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    try:
        data = json.loads(p.stdout)
    except ValueError:
        data = {"ok": p.returncode == 0, "stdout": p.stdout, "stderr": p.stderr}
    data["exit_code"] = p.returncode
    return data


def main() -> None:
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError:
        sys.stderr.write("mcp package not installed. Run: uv sync --extra mcp\n")
        sys.exit(1)

    mcp = FastMCP("editor-tools")

    @mcp.tool()
    def doctor(root: str | None = None, test_hyperframes: bool = False) -> dict:
        """Check macOS environment, ffmpeg/uv/node, backends, disk space, and optional HyperFrames alpha test."""
        a = (["--root", root] if root else []) + (["--test-hyperframes"] if test_hyperframes else [])
        return _call_script("doctor.py", a)

    @mcp.tool()
    def status(root: str | None = None, target: str | None = None) -> dict:
        """Show pipeline stage states, stale stages, next runnable stage, and review counts."""
        a = (["--root", root] if root else []) + (["--target", target] if target else [])
        return _call_script("status.py", a)

    @mcp.tool()
    def preflight(stage: str, root: str | None = None) -> dict:
        """Run the ask rule for a stage, auto-applying allowed defaults and returning unanswered questions."""
        a = [stage] + (["--root", root] if root else [])
        return _call_script("preflight.py", a)

    @mcp.tool()
    def config_set(key: str, value: str, root: str | None = None, save_global: bool = False) -> dict:
        """Set a dotted config path in project.json (and optionally global preferences)."""
        a = [key, value] + (["--root", root] if root else []) + (["--global"] if save_global else [])
        return _call_script("config_set.py", a)

    @mcp.tool()
    def ingest(root: str | None = None, only: str | None = None, force: bool = False) -> dict:
        """Ingest 01_raw/** media, probe facts, build 720p CFR proxies, write manifest.json."""
        a = (["--root", root] if root else []) + (["--only", only] if only else []) + (["--force"] if force else [])
        return _call_script("ingest.py", a)

    @mcp.tool()
    def transcribe(root: str | None = None, only: str | None = None, force: bool = False) -> dict:
        """Transcribe speech clips to word-level timestamps in 04_transcripts/<clip>.words.json."""
        a = (["--root", root] if root else []) + (["--only", only] if only else []) + (["--force"] if force else [])
        return _call_script("transcribe.py", a)

    @mcp.tool()
    def validate_edl(root: str | None = None, fix: bool = True) -> dict:
        """Validate 05_edl/edl.json, snap cuts to frame grid, write edl.resolved.json."""
        a = (["--root", root] if root else []) + (["--fix"] if fix else [])
        return _call_script("validate_edl.py", a)

    @mcp.tool()
    def review_summary(root: str | None = None) -> dict:
        """Summarize pending, deferred, and high-severity items in the review queue."""
        a = ["summary"] + (["--root", root] if root else [])
        return _call_script("review.py", a)

    @mcp.tool()
    def build_timeline(root: str | None = None) -> dict:
        """Build OTIO, FCPXML, markers EDL, SRT and Resolve IMPORT.md."""
        a = ["--root", root] if root else []
        res = _call_script("build_otio.py", a)
        if res.get("ok"):
            res["handoff"] = _call_script("resolve_handoff.py", a)
        return res

    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
