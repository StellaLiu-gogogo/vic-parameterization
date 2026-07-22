#!/usr/bin/env python3
"""Run the July 2003 monthly albedo-method gate for one MODIS tile."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np

from vic_parameter.modis.albedo_monthly import compare_july_2003
from vic_parameter.netcdf import write_netcdf_atomic


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tile", required=True)
    parser.add_argument("--raw-root", type=Path, required=True)
    parser.add_argument("--mcd12-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--oversample", type=int, default=20)
    args = parser.parse_args()
    for path in (args.output, args.map, args.report):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")

    albedo = sorted((args.raw_root / "MCD43A3/2003" / args.tile).glob("*.hdf"))
    lai = sorted((args.raw_root / "MCD15A2H/2003" / args.tile).glob("*.hdf"))
    land_cover = sorted((args.mcd12_root / "MCD12Q1/2003" / args.tile).glob("*.hdf"))
    if len(albedo) != 32 or len(lai) != 5 or len(land_cover) != 1:
        raise ValueError(
            f"Unexpected inputs for {args.tile}: albedo={len(albedo)}, "
            f"lai={len(lai)}, land_cover={len(land_cover)}"
        )

    result, statistics = compare_july_2003(
        albedo, lai, land_cover[0], oversample=args.oversample
    )
    statistics.update({"tile": args.tile, "oversample": args.oversample})
    write_netcdf_atomic(result, args.output)

    differences = result.difference.values
    finite = np.abs(differences[np.isfinite(differences)])
    limit = float(np.quantile(finite, 0.98)) if finite.size else 0.1
    limit = max(limit, 0.005)
    projection = ccrs.PlateCarree()
    fig, axes = plt.subplots(
        4, 4, figsize=(16, 15), subplot_kw={"projection": projection},
        constrained_layout=True,
    )
    extent = [
        float(result.lon.min()), float(result.lon.max()),
        float(result.lat.min()), float(result.lat.max()),
    ]
    mesh = None
    for veg_class, axis in enumerate(axes.flat, start=1):
        mesh = axis.pcolormesh(
            result.lon, result.lat, result.difference.sel(veg_class=veg_class),
            shading="nearest", cmap="coolwarm", vmin=-limit, vmax=limit,
            transform=projection,
        )
        axis.coastlines(resolution="110m", linewidth=0.4)
        axis.set_extent(extent, crs=projection)
        axis.set_title(f"VIC class {veg_class}")
    fig.colorbar(mesh, ax=axes, shrink=0.55, label="albedo difference")
    fig.suptitle(
        f"{args.tile}: July 2003 Dropper-compatible minus daily MCD43-QA WSA"
    )
    args.map.parent.mkdir(parents=True, exist_ok=True)
    temporary_map = args.map.with_suffix(args.map.suffix + ".partial")
    fig.savefig(temporary_map, dpi=170, format="png")
    plt.close(fig)
    temporary_map.replace(args.map)

    args.report.parent.mkdir(parents=True, exist_ok=True)
    temporary_report = args.report.with_suffix(args.report.suffix + ".partial")
    temporary_report.write_text(json.dumps(statistics, indent=2, sort_keys=True) + "\n")
    temporary_report.replace(args.report)
    result.close()
    print(json.dumps(statistics, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
