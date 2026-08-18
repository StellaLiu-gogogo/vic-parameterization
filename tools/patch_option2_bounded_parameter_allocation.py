#!/usr/bin/env python3
"""Expand class-16 allocation for a bounded Option 2 smoke case."""

import argparse
import json
import shutil
from pathlib import Path

import netCDF4
import numpy as np


CLASS_FIELDS = (
    "LAI", "fcanopy", "albedo", "root_depth", "root_fract", "overstory",
    "rarc", "rmin", "RGL", "rad_atten", "wind_atten", "trunk_ratio",
    "wind_h", "displacement", "veg_rough",
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--option2", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--epsilon", type=float, default=1e-12)
    args = parser.parse_args()
    if args.output.exists() or args.manifest.exists():
        raise FileExistsError("refusing to overwrite bounded allocation patch")
    shutil.copyfile(args.source, args.output)
    with netCDF4.Dataset(args.option2) as forcing, netCDF4.Dataset(args.output, "r+") as parameter:
        fallow = np.ma.filled(forcing["seasonal_fallow_fraction"][:], 0)
        needed = np.max(fallow, axis=0) > 0
        cv = np.asarray(parameter["Cv"][:], dtype=np.float64)
        existing = cv[15] > 0
        add = needed & ~existing
        lat, lon = np.asarray(parameter["lat"][:]), np.asarray(parameter["lon"][:])
        donors = np.argwhere(existing)
        if donors.size == 0:
            raise RuntimeError("bounded window has no existing class-16 donor")
        donor_map = {}
        for y, x in np.argwhere(add):
            distance = (lat[donors[:, 0]] - lat[y]) ** 2 + (lon[donors[:, 1]] - lon[x]) ** 2
            donor = donors[int(np.argmin(distance))]
            donor_map[(int(y), int(x))] = (int(donor[0]), int(donor[1]))
            largest = int(np.argmax(cv[:15, y, x]))
            if cv[largest, y, x] < args.epsilon:
                raise RuntimeError("cannot fund class-16 allocation epsilon")
            cv[largest, y, x] -= args.epsilon
            cv[15, y, x] = args.epsilon
        parameter["Cv"][:] = cv
        for name in CLASS_FIELDS:
            variable = parameter[name]
            data = np.ma.filled(variable[:], np.nan)
            for (y, x), (dy, dx) in donor_map.items():
                if variable.ndim == 3:
                    data[15, y, x] = data[15, dy, dx]
                elif variable.ndim == 4:
                    data[15, :, y, x] = data[15, :, dy, dx]
                else:
                    raise ValueError(f"unexpected dimensions for {name}: {variable.dimensions}")
            variable[:] = data
        unresolved = {}
        for name in CLASS_FIELDS:
            values = np.ma.filled(parameter[name][15], np.nan)
            spatial_finite = np.all(np.isfinite(values), axis=0) if values.ndim == 3 else np.isfinite(values)
            unresolved[name] = int((needed & ~spatial_finite).sum())
        closure = np.sum(np.asarray(parameter["Cv"][:]), axis=0)
        maximum_closure_error = float(np.max(np.abs(closure - 1)))
    passed = maximum_closure_error <= 2e-12 and not any(unresolved.values())
    payload = {
        "schema_version": 1, "status": "pass" if passed else "fail",
        "scope": "bounded smoke only; not an accepted global parameter product",
        "needed_cells": int(needed.sum()), "newly_allocated_cells": int(add.sum()),
        "existing_class16_cells": int(existing.sum()), "epsilon": args.epsilon,
        "maximum_cv_closure_error": maximum_closure_error,
        "unresolved_class16_fields": unresolved,
        "donor_map": {f"{y},{x}": f"{dy},{dx}" for (y, x), (dy, dx) in donor_map.items()},
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps(payload, indent=2))
    if not passed:
        raise RuntimeError("bounded Option 2 allocation patch failed QA")


if __name__ == "__main__":
    main()
