#!/usr/bin/env python3
"""Create domain-masked VIC-14 Cv from the 16 raw LC_Type2 slots."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

import netCDF4
import numpy as np

from vic_parameter.landcover import remap_lctype2_to_vic14, threshold_and_normalize_cv


def read(variable, key):
    return np.ma.asarray(variable[key]).astype("float32").filled(np.nan)


def copy_coord(src, dst, name):
    sv = src[name]
    dv = dst.createVariable(name, sv.dtype, sv.dimensions)
    dv[:] = sv[:]
    for attr in sv.ncattrs():
        if attr != "_FillValue":
            dv.setncattr(attr, sv.getncattr(attr))


def create_output(path, source, leading_name=None, leading_values=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid4().hex}.tmp.nc")
    dst = netCDF4.Dataset(tmp, "w", format="NETCDF4")
    if leading_name is not None:
        dst.createDimension(leading_name, len(leading_values))
    dst.createDimension("veg_class", 14)
    dst.createDimension("lat", len(source.dimensions["lat"]))
    dst.createDimension("lon", len(source.dimensions["lon"]))
    if leading_name is not None:
        lv = dst.createVariable(leading_name, np.asarray(leading_values).dtype, (leading_name,))
        lv[:] = leading_values
    vc = dst.createVariable("veg_class", "i2", ("veg_class",))
    vc[:] = np.arange(1, 15, dtype="int16")
    vc.long_name = (
        "1 ENF; 2 EBF; 3 DNF; 4 DBF; 5 mixed forest; 6 closed shrub; "
        "7 open shrub; 8 woody savanna; 9 savanna; 10 grassland; "
        "11 permanent wetland; 12 cropland incl. crop-natural mosaic; "
        "13 urban; 14 barren"
    )
    for name in ("lat", "lon"):
        copy_coord(source, dst, name)
    spatial = (min(120, len(source.dimensions["lat"])), min(480, len(source.dimensions["lon"])))
    cv_dims = ((leading_name,) if leading_name is not None else ()) + ("veg_class", "lat", "lon")
    cv_chunks = ((1,) if leading_name is not None else ()) + (1,) + spatial
    cv = dst.createVariable(
        "Cv", "f4", cv_dims, fill_value=np.nan,
        zlib=True, complevel=4, shuffle=True, fletcher32=True, chunksizes=cv_chunks,
    )
    water = dst.createVariable(
        "excluded_water_fraction", "f4", (((leading_name,) if leading_name is not None else ()) + ("lat", "lon")), fill_value=np.nan,
        zlib=True, complevel=4, shuffle=True, fletcher32=True,
        chunksizes=(((1,) if leading_name is not None else ()) + spatial),
    )
    dst.class_mapping = (
        "LC_Type2 raw 0 water excluded; raw 1-11 -> VIC 1-11; "
        "raw 12+14 -> VIC 12; raw 13 -> VIC 13; raw 15 -> VIC 14"
    )
    dst.domain_mask_applied = "vic_global_5min_domain_nogl.nc mask > 0"
    dst.small_fraction_rule = "retain Cv > 0.001, then normalize terrestrial classes"
    return tmp, dst, cv, water


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dynamic", type=Path, required=True)
    p.add_argument("--static", type=Path, required=True)
    p.add_argument("--domain", type=Path, required=True)
    p.add_argument("--dynamic-output", type=Path, required=True)
    p.add_argument("--static-output", type=Path, required=True)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--threshold", type=float, default=0.001)
    a = p.parse_args()
    for path in (a.dynamic_output, a.static_output, a.manifest):
        if path.exists():
            raise FileExistsError(f"refusing to overwrite {path}")

    report = {"threshold": a.threshold, "mapping": "Dropper VIC-14", "dynamic": []}
    with netCDF4.Dataset(a.domain) as domain:
        mask = read(domain["mask"], (...,)) > 0
        domain_lat = read(domain["lat"], (...,))
        domain_lon = read(domain["lon"], (...,))
    report["domain_active_cells"] = int(mask.sum())

    outputs = []
    try:
        with netCDF4.Dataset(a.dynamic) as src:
            if len(src.dimensions["veg_class"]) != 16:
                raise ValueError("dynamic input must contain 16 raw LC_Type2 slots")
            if not np.array_equal(read(src["lat"], (...,)), domain_lat) or not np.array_equal(read(src["lon"], (...,)), domain_lon):
                raise ValueError("dynamic/domain coordinates differ")
            tmp, dst, out, water_out = create_output(a.dynamic_output, src, "year", src["year"][:])
            outputs.append(tmp)
            for i, year in enumerate(src["year"][:]):
                raw = read(src["Cv"], (i, slice(None), slice(None), slice(None)))
                mapped = remap_lctype2_to_vic14(raw)
                mapped[:, ~mask] = np.nan
                final = threshold_and_normalize_cv(mapped, a.threshold)
                final[:, ~mask] = np.nan
                water = raw[0]
                water[~mask] = np.nan
                out[i] = final
                water_out[i] = water
                active = np.isfinite(final).any(axis=0)
                closure = np.nansum(final, axis=0)
                report["dynamic"].append({
                    "year": int(year), "active_cells": int(active.sum()),
                    "active_domain_cells_without_terrestrial_class": int((mask & ~active).sum()),
                    "active_cells_with_excluded_water": int((mask & np.isfinite(water) & (water > 0)).sum()),
                    "maximum_closure_error": float(np.max(np.abs(closure[active] - 1))),
                })
                dst.sync()
            dst.product_status = "final approved Cv mapping candidate pending acceptance plots"
            dst.close()
            os.replace(tmp, a.dynamic_output)
            outputs.remove(tmp)

        with netCDF4.Dataset(a.static) as src:
            if not np.array_equal(read(src["lat"], (...,)), domain_lat) or not np.array_equal(read(src["lon"], (...,)), domain_lon):
                raise ValueError("static/domain coordinates differ")
            tmp, dst, out, water_out = create_output(a.static_output, src)
            outputs.append(tmp)
            raw = read(src["Cv"], (...,))
            mapped = remap_lctype2_to_vic14(raw)
            mapped[:, ~mask] = np.nan
            final = threshold_and_normalize_cv(mapped, a.threshold)
            final[:, ~mask] = np.nan
            water = raw[0]; water[~mask] = np.nan
            out[:] = final; water_out[:] = water
            active = np.isfinite(final).any(axis=0); closure = np.nansum(final, axis=0)
            report["static"] = {
                "active_cells": int(active.sum()),
                "active_domain_cells_without_terrestrial_class": int((mask & ~active).sum()),
                "maximum_closure_error": float(np.max(np.abs(closure[active] - 1))),
            }
            dst.product_status = "final approved Cv mapping candidate pending acceptance plots"
            dst.source_period = "2003-2022"
            dst.close(); os.replace(tmp, a.static_output); outputs.remove(tmp)

        a.manifest.parent.mkdir(parents=True, exist_ok=True)
        tmp_manifest = a.manifest.with_name(f".{a.manifest.name}.{uuid4().hex}.tmp")
        tmp_manifest.write_text(json.dumps(report, indent=2) + "\n")
        os.replace(tmp_manifest, a.manifest)
    finally:
        for tmp in outputs:
            Path(tmp).unlink(missing_ok=True)


if __name__ == "__main__":
    main()
