#!/usr/bin/env python3
"""Build one annual raw MODIS cropland diagnostic product."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from vic_parameter.human_impact.modis import area_summary, build_year, write_year


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    for path in (args.output, args.summary):
        if path.exists():
            raise FileExistsError(f"refusing to overwrite {path}")
    year, data = build_year(args.source, args.domain)
    write_year(args.output, year, data, args.source, args.domain)
    report = {"year": year, "source": str(args.source.resolve()), "domain": str(args.domain.resolve()), **area_summary(data)}
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    partial = args.summary.with_suffix(args.summary.suffix + ".partial")
    partial.write_text(json.dumps(report, indent=2) + "\n")
    partial.replace(args.summary)
    print(f"wrote {args.output} and {args.summary}")


if __name__ == "__main__":
    main()
