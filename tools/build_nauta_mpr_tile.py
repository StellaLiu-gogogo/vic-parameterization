#!/usr/bin/env python3
"""Build one evidence-locked Nauta MPR reproduction tile."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml
import numpy as np
import xarray as xr

from vic_parameter.netcdf import write_netcdf_atomic
from vic_parameter.soil.mpr_reproduction import build_nauta_mpr_tile


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path("configs/soil/nauta_mpr_reproduced_v1.yaml"))
    parser.add_argument("--bounds", nargs=4, type=float, metavar=("WEST", "EAST", "SOUTH", "NORTH"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--domain", type=Path)
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    west, east, south, north = args.bounds
    tile = build_nauta_mpr_tile(
        config["inputs"], west=west, east=east, south=south, north=north
    )
    if args.domain is not None:
        with xr.open_dataset(args.domain, engine="netcdf4") as domain:
            selected = domain.sel(
                lat=tile.lat, lon=tile.lon, method="nearest", tolerance=1.0e-8
            )
            if not np.allclose(selected.lat, tile.lat) or not np.allclose(selected.lon, tile.lon):
                raise ValueError("Canonical domain and MPR tile coordinates differ")
            active = np.asarray(selected["mask"].values) > 0
        tile["active_mask"] = (("lat", "lon"), active)
        for name in tuple(tile.data_vars):
            if name == "active_mask":
                continue
            tile[name] = tile[name].where(tile["active_mask"])
        tile.attrs["canonical_domain"] = str(args.domain.resolve())
    tile.attrs["reproduction_config"] = str(args.config.resolve())
    write_netcdf_atomic(tile, args.output)
    report = {
        "schema_version": 1,
        "product_id": config["product_id"],
        "bounds": {"west": west, "east": east, "south": south, "north": north},
        "shape": {name: int(size) for name, size in tile.sizes.items()},
        "active_cell_count": int(tile["active_mask"].sum()) if "active_mask" in tile else None,
        "output": str(args.output.resolve()),
        "status": "built_not_yet_reference_regressed",
    }
    if args.report.exists():
        raise FileExistsError(f"Refusing to overwrite {args.report}")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.report.with_suffix(args.report.suffix + ".partial")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(args.report)


if __name__ == "__main__":
    main()
