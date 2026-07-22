#!/usr/bin/env python3
"""Create a metadata-only schema report without loading NetCDF arrays."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from netCDF4 import Dataset


def json_value(value):
    if hasattr(value, "tolist"):
        return value.tolist()
    if isinstance(value, bytes):
        return value.decode(errors="replace")
    return value


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite report: {output}")

    with Dataset(args.input, "r") as source:
        dimensions = {
            name: {"size": len(dim), "unlimited": dim.isunlimited()}
            for name, dim in source.dimensions.items()
        }
        variables = {}
        for name, variable in source.variables.items():
            filters = variable.filters() or {}
            chunking = variable.chunking()
            variables[name] = {
                "dimensions": list(variable.dimensions),
                "shape": list(variable.shape),
                "dtype": str(variable.dtype),
                "chunking": json_value(chunking),
                "filters": {key: json_value(value) for key, value in filters.items()},
                "attributes": {
                    key: json_value(variable.getncattr(key))
                    for key in variable.ncattrs()
                },
            }
        report = {
            "schema_version": 1,
            "audited_utc": datetime.now(timezone.utc).isoformat(),
            "source": str(args.input.resolve()),
            "source_size_bytes": args.input.stat().st_size,
            "dimensions": dimensions,
            "global_attributes": {
                key: json_value(source.getncattr(key)) for key in source.ncattrs()
            },
            "variables": variables,
        }

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".partial")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    temporary.replace(output)
    print(json.dumps({"output": str(output), "variables": len(variables)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
