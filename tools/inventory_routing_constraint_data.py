#!/usr/bin/env python3
"""Create a read-only inventory of local routing-constraint datasets."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


PATTERNS = {
    "hydrobasins": ("*hydrobasin*", "*hybas*"),
    "hydrolakes": ("*hydrolake*", "*hylak*"),
    "endorheic": ("*endorheic*", "*endo*basin*"),
}


def inventory(roots: list[Path]) -> dict:
    result = {"roots": [str(root) for root in roots], "datasets": {}}
    for dataset, patterns in PATTERNS.items():
        matches: set[str] = set()
        for root in roots:
            if not root.exists():
                continue
            for pattern in patterns:
                matches.update(str(path) for path in root.rglob(pattern) if path.is_file())
        result["datasets"][dataset] = sorted(matches)
    result["ready"] = bool(
        result["datasets"]["hydrobasins"] and result["datasets"]["hydrolakes"]
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("roots", type=Path, nargs="+")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = inventory(args.roots)
    payload = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        if args.output.exists():
            raise FileExistsError(f"refusing to overwrite {args.output}")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)


if __name__ == "__main__":
    main()
