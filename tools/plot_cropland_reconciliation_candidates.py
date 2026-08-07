#!/usr/bin/env python3
"""Plot Candidate-L realized cropland increments and unmet-capacity cells."""

from __future__ import annotations

import argparse
from pathlib import Path

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LogNorm
from netCDF4 import Dataset

from analyze_mirca_only_cropland import REGIONS


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args()
    with Dataset(args.domain) as domain:
        area_ha = np.asarray(domain["area"][:], dtype=np.float64) / 1.0e4
    args.output_root.mkdir(parents=True, exist_ok=True)
    projection = ccrs.PlateCarree()
    panels = [("Global", (-180, 180, -56, 84)), *REGIONS.items()]
    for year in (2005, 2010, 2015):
        path = args.root / f"MODIS_MIRCA_cropland_reconciliation_LMU_{year}_VIC14_domain_nogl.nc"
        with Dataset(path) as dataset:
            lat = np.asarray(dataset["lat"][:])
            lon = np.asarray(dataset["lon"][:])
            realized = np.ma.filled(dataset["realized_increment"][0], np.nan) * area_ha
            unmet = np.ma.filled(dataset["unmet_increment"][0], 0) * area_ha
        positive = realized[np.isfinite(realized) & (realized > 0)]
        norm = LogNorm(vmin=max(1.0, float(np.quantile(positive, 0.01))), vmax=float(np.quantile(positive, 0.995)))
        fig, axes = plt.subplots(2, 4, figsize=(20, 9), subplot_kw={"projection": projection}, constrained_layout=True)
        image = None
        for axis, (name, extent) in zip(axes.flat, panels, strict=True):
            axis.set_extent(extent, crs=projection)
            axis.add_feature(cfeature.LAND, facecolor="#eee9de", zorder=0)
            axis.add_feature(cfeature.COASTLINE, linewidth=0.45, zorder=3)
            axis.add_feature(cfeature.BORDERS, linewidth=0.25, zorder=3)
            image = axis.pcolormesh(lon, lat, np.where(realized > 0, realized, np.nan), cmap="YlGn", norm=norm, shading="auto", transform=projection, rasterized=True)
            rows, columns = np.where(unmet > 1.0)
            in_extent = (lon[columns] >= extent[0]) & (lon[columns] <= extent[1]) & (lat[rows] >= extent[2]) & (lat[rows] <= extent[3])
            stride = max(1, int(np.sum(in_extent) / 2500))
            selected = np.flatnonzero(in_extent)[::stride]
            axis.scatter(lon[columns[selected]], lat[rows[selected]], s=1.0, c="#b2182b", alpha=0.55, transform=projection, zorder=2)
            axis.set_title(name)
        assert image is not None
        colorbar = fig.colorbar(image, ax=axes, orientation="horizontal", shrink=0.72, pad=0.035)
        colorbar.set_label("Realized Candidate-L cropland increment (ha per cell)")
        fig.suptitle(
            f"{year} Candidate L: MODIS-MIRCA reconciled cropland increment\n"
            "Red points: unmet donor capacity >1 ha; low vegetation first, barren second",
            fontsize=15,
        )
        output = args.output_root / f"cropland_reconciliation_candidate_L_{year}_global_regions.png"
        if output.exists():
            raise FileExistsError(f"refusing to overwrite {output}")
        fig.savefig(output, dpi=180)
        plt.close(fig)
        print(f"wrote {output}")


if __name__ == "__main__":
    main()
