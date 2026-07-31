#!/usr/bin/env python3
"""Compare MODIS observation coverage for tiny and retained Cv class-cells."""

from __future__ import annotations
import argparse, json, os
from pathlib import Path
from uuid import uuid4
import netCDF4
import numpy as np


BINS = ((0.0, 0.001), (0.001, 0.005), (0.005, 0.01), (0.01, 1.1))


def summarize(mask, valid_count, ntime):
    n = int(mask.sum())
    slots = int(valid_count[mask].sum()) if n else 0
    return {
        "class_cells": n,
        "valid_month_slots": slots,
        "possible_month_slots": n * ntime,
        "mean_valid_fraction": float(slots / (n * ntime)) if n else None,
        "never_observed_class_cells": int((mask & (valid_count == 0)).sum()),
        "never_observed_fraction": float((valid_count[mask] == 0).mean()) if n else None,
        "full_240_month_class_cells": int((mask & (valid_count == ntime)).sum()),
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cv", type=Path, required=True)
    p.add_argument("--dynamic", type=Path, required=True)
    p.add_argument("--product", choices=("lai", "ndvi"), required=True)
    p.add_argument("--report", type=Path, required=True)
    a = p.parse_args()
    if a.report.exists(): raise FileExistsError(a.report)
    report = {"status":"small_cv_observation_coverage", "product":a.product,
              "cv":str(a.cv.resolve()), "dynamic":str(a.dynamic.resolve()),
              "cv_definition":"maximum annual Cv over 2003-2022 per vegetation class-cell",
              "bins":[], "classes":{}}
    aggregate = {tier:[np.zeros(2,dtype="int64") for _ in BINS] for tier in ("strict","usable")}
    aggregate_cells = np.zeros(len(BINS), dtype="int64")
    aggregate_never = {tier:np.zeros(len(BINS),dtype="int64") for tier in ("strict","usable")}
    with netCDF4.Dataset(a.cv) as cvds, netCDF4.Dataset(a.dynamic) as ds:
        ntime = len(ds.dimensions["time"])
        for k in range(16):
            max_cv = np.zeros((len(ds.dimensions["lat"]),len(ds.dimensions["lon"])),dtype="f4")
            for y in range(len(cvds.dimensions["year"])):
                values=np.asarray(np.ma.filled(cvds["Cv"][y,k],0),dtype="f4")
                max_cv=np.maximum(max_cv,np.where(np.isfinite(values),values,0))
            counts={tier:np.zeros(max_cv.shape,dtype="u2") for tier in ("strict","usable")}
            for t in range(ntime):
                for tier in counts:
                    values=np.asarray(np.ma.filled(ds[f"{a.product}_{tier}"][t,k],np.nan),dtype="f4")
                    counts[tier] += np.isfinite(values)
            entries=[]
            for i,(low,high) in enumerate(BINS):
                mask=(max_cv>low)&(max_cv<=high)
                entry={"cv_gt":low,"cv_le":high}
                aggregate_cells[i] += int(mask.sum())
                for tier in counts:
                    result=summarize(mask,counts[tier],ntime); entry[tier]=result
                    aggregate[tier][i][0] += result["valid_month_slots"]
                    aggregate[tier][i][1] += result["possible_month_slots"]
                    aggregate_never[tier][i] += result["never_observed_class_cells"]
                entries.append(entry)
            report["classes"][str(k+1)]=entries
    for i,(low,high) in enumerate(BINS):
        entry={"cv_gt":low,"cv_le":high,"class_cells":int(aggregate_cells[i])}
        for tier in ("strict","usable"):
            valid,possible=aggregate[tier][i]
            entry[tier]={
                "valid_month_slots":int(valid),"possible_month_slots":int(possible),
                "mean_valid_fraction":float(valid/possible) if possible else None,
                "never_observed_class_cells":int(aggregate_never[tier][i]),
                "never_observed_fraction":float(aggregate_never[tier][i]/aggregate_cells[i]) if aggregate_cells[i] else None,
            }
        report["bins"].append(entry)
    a.report.parent.mkdir(parents=True,exist_ok=True)
    tmp=a.report.with_name(f".{a.report.name}.{uuid4().hex}.tmp")
    tmp.write_text(json.dumps(report,indent=2)+"\n"); os.replace(tmp,a.report)

if __name__ == "__main__": main()
