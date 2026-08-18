#!/usr/bin/env python3
"""Audit crop allocated from the numerical natural barren fallback."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import netCDF4
import numpy as np


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pattern", required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--figure", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.figure.exists() or args.report.exists():
        raise FileExistsError("refusing to overwrite barren-crop QA")
    with netCDF4.Dataset(args.domain) as domain:
        area_mha = np.asarray(domain["area"][:], dtype=np.float64) / 1e10
    annual = []
    maximum = None
    count = None
    lat = lon = None
    max_provenance_error = max_residual_error = max_closure_error = 0.0
    for year in range(2003, 2023):
        path = Path(args.pattern.format(year=year))
        with netCDF4.Dataset(path) as source:
            if lat is None:
                lat = np.asarray(source["lat"][:]); lon = np.asarray(source["lon"][:])
            cv = np.ma.filled(source["Cv"][:], np.nan)
            fallback = np.ma.filled(source["natural_barren_fallback_flag"][:], 255) == 1
            provenance = np.ma.filled(source["crop_from_numerical_barren_fraction"][:], np.nan)
        crop = np.nansum(cv[[11, 13, 14]], axis=0)
        expected = np.where(fallback, crop, 0.0)
        active = np.isfinite(cv).any(axis=0)
        max_provenance_error = max(max_provenance_error, float(np.nanmax(np.abs(provenance[active] - expected[active]))))
        max_residual_error = max(max_residual_error, float(np.max(np.abs(cv[15, fallback] - (1.0 - crop[fallback])))))
        max_closure_error = max(max_closure_error, float(np.max(np.abs(np.nansum(cv[:, active], axis=0) - 1.0))))
        maximum = expected.copy() if maximum is None else np.maximum(maximum, expected)
        count = (expected > 0).astype(np.uint8) if count is None else count + (expected > 0)
        annual.append({
            "year": year, "cells": int(np.sum(expected > 0)),
            "area_mha": float(np.sum(expected * area_mha, dtype=np.float64)),
            "maximum_fraction": float(np.max(expected)),
        })
    tolerance = 3e-7
    if max_provenance_error > tolerance or max_residual_error > tolerance or max_closure_error > tolerance:
        raise RuntimeError("barren-crop numerical consistency QA failed")
    union = count > 0
    coordinates = [{"lat": float(lat[y]), "lon": float(lon[x]), "active_years": int(count[y, x]), "maximum_fraction": float(maximum[y, x])} for y, x in zip(*np.nonzero(union), strict=True)]

    args.figure.parent.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(15, 12))
    axes = [fig.add_subplot(2, 2, 1, projection=ccrs.Robinson())]
    axes += [fig.add_subplot(2, 2, i, projection=ccrs.PlateCarree()) for i in (2, 3, 4)]
    extents = [None, [-130, -60, 0, 55], [60, 155, -15, 60], [-20, 60, -40, 40]]
    titles = ["Global", "Americas", "Asia", "Africa and Europe"]
    field = np.where(union, maximum, np.nan)
    mesh = None
    for ax, extent, title in zip(axes, extents, titles, strict=True):
        mesh = ax.pcolormesh(lon, lat, field, transform=ccrs.PlateCarree(), cmap="YlOrRd", vmin=0, vmax=max(0.01, float(np.nanpercentile(field, 99))), rasterized=True)
        ax.coastlines(linewidth=0.45); ax.set_title(title)
        if extent is None: ax.set_global()
        else: ax.set_extent(extent, crs=ccrs.PlateCarree())
    fig.suptitle("Maximum annual crop fraction allocated from numerical barren fallback, 2003-2022")
    fig.colorbar(mesh, ax=axes, orientation="horizontal", pad=0.04, label="maximum crop fraction")
    fig.savefig(args.figure, dpi=180, bbox_inches="tight"); plt.close(fig)
    payload = {
        "schema_version": 1, "status": "pass",
        "union_cells": int(union.sum()),
        "maximum_provenance_error": max_provenance_error,
        "maximum_barren_residual_error": max_residual_error,
        "maximum_cv_closure_error": max_closure_error,
        "annual": annual, "union_coordinates": coordinates,
        "figure": str(args.figure.resolve()),
    }
    args.report.parent.mkdir(parents=True, exist_ok=True); args.report.write_text(json.dumps(payload, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
