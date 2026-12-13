"""S8 graphics-plan helper: list available HyperFrames templates and their parameter schemas."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, config as C, io_atomic, schemas


def load_templates(root: Path) -> dict[str, dict]:
    hf_dir = C.Paths(root).templates_hf
    out: dict[str, dict] = {}
    if not hf_dir.exists():
        return out
    for tjson in sorted(hf_dir.glob("*/template.json")):
        raw = io_atomic.read_json(tjson)
        tm = schemas.TemplateManifest.model_validate(raw)
        d = tm.model_dump(mode="json", exclude_none=True)
        d["_dir"] = str(tjson.parent)
        out[tm.name] = d
    return out


def main(args):
    root = cli.root_of(args)
    templates = load_templates(root)
    if not args.json:
        for name, t in templates.items():
            req = [k for k, v in t.get("params", {}).items() if v.get("required")]
            print(f"  {name:18s} dur={t.get('default_duration_s')}s alpha={t.get('alpha')} req={req} — {t.get('description', '')}")
        return cli.OK
    return {
        "summary": f"{len(templates)} HyperFrames template(s) available",
        "templates": {k: {kk: vv for kk, vv in v.items() if kk != "_dir"} for k, v in templates.items()},
    }


if __name__ == "__main__":
    cli.run(main, cli.parser(__doc__, stage="graphics_plan"))
