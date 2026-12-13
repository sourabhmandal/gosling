"""Export JSON Schemas from scripts/lib/schemas.py into scripts/schemas/*.schema.json."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import cli, io_atomic, schemas


def main(args):
    out_dir = Path(__file__).resolve().parent / "schemas"
    written = []
    for name, model in schemas.ALL_MODELS.items():
        dst = out_dir / f"{name}.schema.json"
        if not args.dry_run:
            io_atomic.write_json(dst, model.model_json_schema())
        written.append(str(dst))
    return {"summary": f"wrote {len(written)} JSON schemas to {out_dir}", "files": written}


if __name__ == "__main__":
    cli.run(main, cli.parser(__doc__))
