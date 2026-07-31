#!/usr/bin/env python3
"""Quantify how small-Cv thresholds alter vegetation tiles and retained mass."""

from __future__ import annotations
import argparse, json, os
from pathlib import Path
from uuid import uuid4
import netCDF4
import numpy as np


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cv", type=Path, required=True)
    p.add_argument("--thresholds", type=float, nargs="+", required=True)
    p.add_argument("--diagnostic", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    a = p.parse_args()
    thresholds = np.asarray(sorted(set(a.thresholds)), dtype="f4")
    if thresholds[0] < 0 or a.diagnostic.exists() or a.report.exists():
        raise ValueError("thresholds must be nonnegative and outputs must not exist")
    with netCDF4.Dataset(a.cv) as src:
        cv = src["Cv"]
        ny, nc, nlat, nlon = cv.shape
        union = np.zeros((len(thresholds), nlat, nlon), dtype="u1")
        years = []
        for y in range(ny):
            total = np.zeros((nlat, nlon), dtype="f8")
            kept = np.zeros((len(thresholds), nlat, nlon), dtype="f8")
            nveg = np.zeros((len(thresholds), nlat, nlon), dtype="u1")
            for k in range(nc):
                values = np.asarray(np.ma.filled(cv[y, k], 0), dtype="f4")
                values = np.where(np.isfinite(values) & (values > 0), values, 0)
                total += values
                for i, threshold in enumerate(thresholds):
                    selected = values > threshold
                    kept[i] += np.where(selected, values, 0)
                    nveg[i] += selected
            union = np.maximum(union, nveg)
            land = total > 0
            years.append({
                "year_index": y,
                "active_cells": int(land.sum()),
                "thresholds": [{
                    "threshold": float(t),
                    "retained_cv_fraction": float(kept[i].sum() / total.sum()),
                    "mean_nveg_active_cell": float(nveg[i][land].mean()),
                    "cells_losing_all_vegetation": int((land & (nveg[i] == 0)).sum()),
                } for i, t in enumerate(thresholds)],
            })
        a.diagnostic.parent.mkdir(parents=True, exist_ok=True)
        tmp = a.diagnostic.with_name(f".{a.diagnostic.name}.{uuid4().hex}.tmp.nc")
        with netCDF4.Dataset(tmp, "w", format="NETCDF4") as dst:
            dst.createDimension("threshold", len(thresholds))
            dst.createDimension("lat", nlat); dst.createDimension("lon", nlon)
            tv = dst.createVariable("threshold", "f4", ("threshold",)); tv[:] = thresholds
            for name in ("lat", "lon"):
                sv = src[name]; dv = dst.createVariable(name, sv.dtype, sv.dimensions)
                dv[:] = sv[:]
            uv = dst.createVariable("maximum_annual_nveg", "u1", ("threshold", "lat", "lon"),
                zlib=True, complevel=4, shuffle=True, chunksizes=(1, min(240,nlat), min(480,nlon)))
            uv[:] = union
            dst.note = "Maximum annual number of Cv classes above each threshold, 2003-2022"
        os.replace(tmp, a.diagnostic)
    report = {"status":"candidate_threshold_evidence", "cv":str(a.cv.resolve()),
              "thresholds":[float(x) for x in thresholds], "years":years,
              "diagnostic":str(a.diagnostic.resolve())}
    a.report.parent.mkdir(parents=True, exist_ok=True)
    tmpj = a.report.with_name(f".{a.report.name}.{uuid4().hex}.tmp")
    tmpj.write_text(json.dumps(report, indent=2)+"\n"); os.replace(tmpj, a.report)

if __name__ == "__main__": main()
