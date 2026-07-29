#!/usr/bin/env python3
"""Numerical and Cartopy QA for a VIC snow-band NetCDF."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from netCDF4 import Dataset


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--figure", type=Path, required=True)
    args = parser.parse_args()
    for target in (args.report, args.figure):
        if target.exists():
            raise FileExistsError(f"refusing to overwrite {target}")
        target.parent.mkdir(parents=True, exist_ok=True)

    with Dataset(args.input) as ds, Dataset(args.domain) as domain:
        lon = np.asarray(ds["lon"][:])
        lat = np.asarray(ds["lat"][:])
        mask_name = "mask" if "mask" in domain.variables else "run_cell"
        active = np.ma.filled(domain[mask_name][:], 0).astype(bool)
        nelev = np.ma.asarray(ds["Nelev"][:])
        elev = np.ma.asarray(ds["elev"][:])
        band_elev = np.ma.asarray(ds["elevation"][:])
        area = np.ma.asarray(ds["AreaFract"][:])
        precip = np.ma.asarray(ds["Pfactor"][:])

    area_sum = np.ma.sum(area, axis=0)
    precip_sum = np.ma.sum(precip, axis=0)
    weighted_elev = np.ma.sum(area * band_elev, axis=0)
    area_error = np.abs(np.asarray(area_sum) - 1)
    precip_error = np.abs(np.asarray(precip_sum) - 1)
    elevation_error = np.abs(np.asarray(weighted_elev) - np.asarray(elev))
    valid = active & ~np.ma.getmaskarray(nelev)
    band_number = np.arange(1, band_elev.shape[0] + 1)[:, None, None]
    per_cell_inactive_band = valid[None, :, :] & (band_number > nelev[None, :, :])
    per_cell_active_band = valid[None, :, :] & (band_number <= nelev[None, :, :])
    tolerance = 1e-5  # VIC shared-image AREA_SUM_ERROR_THRESH
    failures = {
        "missing_active_cells": int(np.count_nonzero(active & ~valid)),
        "nonfill_inactive_Nelev_cells": int(
            np.count_nonzero((~active) & ~np.ma.getmaskarray(nelev))
        ),
        "nonfill_inactive_elev_cells": int(
            np.count_nonzero((~active) & ~np.ma.getmaskarray(elev))
        ),
        "area_sum_failures": int(np.count_nonzero(valid & (area_error > tolerance))),
        "precipitation_sum_failures": int(
            np.count_nonzero(valid & (precip_error > tolerance))
        ),
        "mean_elevation_failures": int(
            np.count_nonzero(valid & (elevation_error > tolerance))
        ),
        "negative_area_cells": int(np.count_nonzero((area < 0).filled(False))),
        "negative_precipitation_cells": int(
            np.count_nonzero((precip < 0).filled(False))
        ),
        "active_band_nonpositive_area": int(
            np.count_nonzero(per_cell_active_band & (area.filled(0) <= 0))
        ),
        "inactive_band_nonzero_area": int(
            np.count_nonzero(per_cell_inactive_band & (area.filled(0) != 0))
        ),
        "inactive_band_nonzero_precipitation": int(
            np.count_nonzero(per_cell_inactive_band & (precip.filled(0) != 0))
        ),
        "inactive_band_nonzero_tfactor_elevation_offset": int(
            np.count_nonzero(
                per_cell_inactive_band
                & (
                    np.abs(band_elev.filled(0) - elev.filled(0)[None, :, :])
                    > tolerance
                )
            )
        ),
    }
    report = {
        "status": "pass" if not any(failures.values()) else "fail",
        "input": str(args.input.resolve()),
        "domain": str(args.domain.resolve()),
        "vic_tolerance": tolerance,
        "active_cells": int(np.count_nonzero(active)),
        "failures": failures,
        "Nelev_histogram": {
            str(i): int(np.count_nonzero(valid & (nelev == i)))
            for i in range(1, band_elev.shape[0] + 1)
        },
        "active_elevation_range_m": [
            float(np.min(elev[valid])),
            float(np.max(elev[valid])),
        ],
        "active_cells_below_sea_level": int(np.count_nonzero(valid & (elev < 0))),
    }
    args.report.write_text(json.dumps(report, indent=2) + "\n")

    plot_fields = [
        (np.ma.masked_where(~valid, nelev), "Active snow bands", "viridis"),
        (np.ma.masked_where(~valid, elev), "Mean elevation (m)", "terrain"),
        (
            np.ma.masked_where(
                ~valid,
                np.ma.max(
                    np.ma.masked_where(area <= 0, band_elev), axis=0
                )
                - np.ma.min(np.ma.masked_where(area <= 0, band_elev), axis=0),
            ),
            "Band elevation range (m)",
            "magma",
        ),
        (
            np.ma.masked_where(~valid, area_error),
            "|sum(AreaFract) - 1|",
            "inferno",
        ),
    ]
    fig, axes = plt.subplots(
        2,
        2,
        figsize=(16, 8),
        subplot_kw={"projection": ccrs.PlateCarree()},
        constrained_layout=True,
    )
    for ax, (field, title, cmap) in zip(axes.ravel(), plot_fields):
        image = ax.pcolormesh(
            lon, lat, field, shading="auto", cmap=cmap, transform=ccrs.PlateCarree()
        )
        ax.coastlines(linewidth=0.4)
        ax.set_global()
        ax.set_title(title)
        fig.colorbar(image, ax=ax, shrink=0.75)
    fig.suptitle(f"VIC snow-band QA: {args.input.name}")
    fig.savefig(args.figure, dpi=160)
    plt.close(fig)

    if report["status"] != "pass":
        raise SystemExit("snow-band QA failed; inspect report")


if __name__ == "__main__":
    main()
