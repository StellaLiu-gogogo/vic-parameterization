#!/usr/bin/env python3
"""Build bundle-ready NAT-S Cv/Nveg/LAI/fcanopy/albedo fields."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import netCDF4
import numpy as np


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cv", required=True)
    parser.add_argument("--lai", required=True)
    parser.add_argument("--fcanopy", required=True)
    parser.add_argument("--albedo", required=True)
    parser.add_argument("--coordinate-template", help="Authoritative lat/lon coordinates for bundle compatibility")
    parser.add_argument("--output", required=True)
    parser.add_argument("--y-chunk", type=int, default=84)
    parser.add_argument("--compression-level", type=int, default=4)
    args = parser.parse_args()

    output = Path(args.output)
    if output.exists():
        raise FileExistsError(f"refusing to overwrite {output}")
    partial = output.with_suffix(output.suffix + ".partial")
    if partial.exists():
        raise FileExistsError(f"stale partial output exists: {partial}")
    output.parent.mkdir(parents=True, exist_ok=True)
    sources = [netCDF4.Dataset(path) for path in (args.cv, args.lai, args.fcanopy, args.albedo)]
    coordinate_template = netCDF4.Dataset(args.coordinate_template) if args.coordinate_template else None
    cv_source, lai_source, fcanopy_source, albedo_source = sources
    try:
        for source in sources[1:]:
            if not np.array_equal(cv_source["lat"][:], source["lat"][:]):
                raise ValueError("latitude coordinates differ")
            if not np.array_equal(cv_source["lon"][:], source["lon"][:]):
                raise ValueError("longitude coordinates differ")
        coordinate_source = coordinate_template or cv_source
        for dimension in ("lat", "lon"):
            source_values = np.asarray(cv_source[dimension][:], dtype="f8")
            target_values = np.asarray(coordinate_source[dimension][:], dtype="f8")
            if source_values.shape != target_values.shape or not np.allclose(
                source_values, target_values, rtol=0.0, atol=1.0e-10
            ):
                raise ValueError(f"{dimension} does not represent the authoritative grid")
        nlat, nlon = cv_source["Cv"].shape[-2:]
        fill = np.float32(np.nan)
        with netCDF4.Dataset(partial, "w", format="NETCDF4") as target:
            for name, size in (("veg_class", 14), ("month", 12), ("lat", nlat), ("lon", nlon)):
                target.createDimension(name, size)
            for name, values, dtype in (
                ("veg_class", np.arange(1, 15), "i2"),
                ("month", np.arange(1, 13), "i2"),
                ("lat", coordinate_source["lat"][:], coordinate_source["lat"].dtype),
                ("lon", coordinate_source["lon"][:], coordinate_source["lon"].dtype),
            ):
                target.createVariable(name, dtype, (name,))[:] = values
            cv_out = target.createVariable(
                "Cv", "f4", ("veg_class", "lat", "lon"), fill_value=fill,
                zlib=True, complevel=args.compression_level, shuffle=True,
                chunksizes=(1, min(args.y_chunk, nlat), min(864, nlon)),
            )
            nveg_out = target.createVariable(
                "Nveg", "i4", ("lat", "lon"), fill_value=np.int32(-9999),
                zlib=True, complevel=args.compression_level, shuffle=True,
                chunksizes=(min(args.y_chunk, nlat), min(864, nlon)),
            )
            fields = {}
            for name in ("LAI", "fcanopy", "albedo"):
                fields[name] = target.createVariable(
                    name, "f4", ("veg_class", "month", "lat", "lon"), fill_value=fill,
                    zlib=True, complevel=args.compression_level, shuffle=True,
                    chunksizes=(1, 1, min(args.y_chunk, nlat), min(864, nlon)),
                )
            target.product_id = "natural_static_vegetation_barren_fallback_v1"
            target.Cv_source = str(Path(args.cv).resolve())
            target.LAI_source = str(Path(args.lai).resolve())
            target.fcanopy_source = str(Path(args.fcanopy).resolve())
            target.albedo_source = str(Path(args.albedo).resolve())
            if args.coordinate_template:
                target.authoritative_coordinate_source = str(Path(args.coordinate_template).resolve())
                target.coordinate_snap_tolerance_degrees = 1.0e-10
            target.Nveg_rule = "count Cv>0 among VIC classes 1-13; class 14 bare is excluded"
            target.barren_fallback_rule = "Cv14=1 Nveg=0 LAI=0 fcanopy=0 albedo=0.2"

            inputs = {"LAI": lai_source["lai"], "fcanopy": fcanopy_source["fcanopy"], "albedo": albedo_source["albedo"]}
            for start in range(0, nlat, args.y_chunk):
                stop = min(start + args.y_chunk, nlat)
                cv = np.ma.filled(cv_source["Cv"][:, start:stop, :], np.nan).astype("f4")
                active = np.any(np.isfinite(cv), axis=0)
                closure = np.nansum(cv, axis=0)
                if np.any(active & ~np.isclose(closure, 1.0, atol=1e-5)):
                    raise ValueError(f"Cv closure failed in latitude rows {start}:{stop}")
                fallback = active & np.isclose(cv[13], 1.0) & np.all(np.nan_to_num(cv[:13]) == 0, axis=0)
                cv_out[:, start:stop, :] = cv
                nveg = np.full(active.shape, -9999, dtype="i4")
                nveg[active] = np.count_nonzero(np.nan_to_num(cv[:13]) > 0, axis=0)[active]
                nveg_out[start:stop, :] = nveg
                for output_name, source in inputs.items():
                    # Approved sources use (month, veg_class, lat, lon); bundle uses veg first.
                    data = np.ma.filled(source[:, :, start:stop, :], np.nan).astype("f4").transpose(1, 0, 2, 3)
                    for month in range(12):
                        if output_name == "albedo":
                            data[13, month][fallback] = 0.2
                        else:
                            data[13, month][fallback] = 0.0
                    positive = cv > 0
                    if np.any(positive[:, None, :, :] & ~np.isfinite(data)):
                        raise ValueError(f"{output_name} missing on positive-Cv tile in rows {start}:{stop}")
                    fields[output_name][:, :, start:stop, :] = data
        os.replace(partial, output)
    except Exception:
        partial.unlink(missing_ok=True)
        raise
    finally:
        for source in sources:
            source.close()
        if coordinate_template is not None:
            coordinate_template.close()


if __name__ == "__main__":
    main()
