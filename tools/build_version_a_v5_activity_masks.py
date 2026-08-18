#!/usr/bin/env python3
"""Build the B0 bit-packed activity and provenance masks for Version A v5."""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

from vic_parameter.human_impact.activity_masks import pack_class_activity


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-glob", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--row-chunk", type=int, default=120)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    paths = [Path(item) for item in sorted(glob.glob(args.input_glob))]
    if len(paths) != 20:
        raise ValueError(f"expected 20 annual Cv files, found {len(paths)}")

    years = np.array([int(path.stem.split("_v5_")[1].split("_")[0]) for path in paths], dtype=np.int16)
    if not np.array_equal(years, np.arange(2003, 2023)):
        raise ValueError(f"expected years 2003--2022, got {years.tolist()}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    counts: list[dict[str, object]] = []

    with Dataset(paths[0]) as first, Dataset(args.output, "w", format="NETCDF4") as target:
        nlat, nlon = len(first.dimensions["lat"]), len(first.dimensions["lon"])
        target.createDimension("year", len(paths))
        target.createDimension("time", len(paths) * 12)
        target.createDimension("lat", nlat)
        target.createDimension("lon", nlon)
        target.createVariable("year", "i2", ("year",))[:] = years
        target.createVariable("time", "i2", ("time",))[:] = np.arange(len(paths) * 12)
        month_year = target.createVariable("month_to_year_index", "u1", ("time",))
        month_year.long_name = "zero-based annual activity-mask index for each monthly canopy record"
        month_year[:] = np.repeat(np.arange(len(paths), dtype=np.uint8), 12)
        for name in ("lat", "lon"):
            variable = target.createVariable(name, first[name].dtype, (name,))
            variable.setncatts(first[name].__dict__)
            variable[:] = first[name][:]

        compression = {"zlib": True, "complevel": 4, "shuffle": True, "chunksizes": (1, min(args.row_chunk, nlat), min(720, nlon))}
        annual = target.createVariable("class_activity_bits", "u2", ("year", "lat", "lon"), **compression)
        annual.long_name = "annual Cv-positive mask; bit 0 is class 1 and bit 15 is class 16"
        annual.flag_masks = np.array([1 << i for i in range(16)], dtype=np.uint16)
        annual.flag_meanings = " ".join(f"class_{i}" for i in range(1, 17))
        union = target.createVariable("class_union_bits", "u2", ("lat", "lon"), zlib=True, complevel=4, shuffle=True)
        union.long_name = "2003-2022 union of class_activity_bits"
        provenance = {}
        for name, description in {
            "ordinary_crop_active": "Candidate-L crop activity not sourced exclusively from numerical barren",
            "crop_from_numerical_barren_active": "crop fraction drawn from natural numerical-barren fallback",
            "residual_numerical_barren_active": "natural numerical-barren fallback retaining positive class-16 Cv",
        }.items():
            variable = target.createVariable(name, "u1", ("year", "lat", "lon"), **compression)
            variable.long_name = description
            provenance[name] = variable

        union_buffer = np.zeros((nlat, nlon), dtype=np.uint16)
        for year_index, path in enumerate(paths):
            class_counts = np.zeros(16, dtype=np.int64)
            ordinary_count = from_barren_count = residual_count = 0
            with Dataset(path) as source:
                if not np.array_equal(source["veg_class"][:], np.arange(1, 17)):
                    raise ValueError(f"unexpected class order in {path}")
                for row0 in range(0, nlat, args.row_chunk):
                    row1 = min(row0 + args.row_chunk, nlat)
                    cv = source["Cv"][:, row0:row1, :]
                    bits = pack_class_activity(cv)
                    annual[year_index, row0:row1, :] = bits
                    union_buffer[row0:row1, :] |= bits
                    class_counts += np.array([np.count_nonzero(bits & np.uint16(1 << i)) for i in range(16)])

                    crop = np.nansum(np.ma.filled(cv[[11, 13, 14]], np.nan), axis=0)
                    from_barren_fraction = np.ma.filled(source["crop_from_numerical_barren_fraction"][row0:row1, :], np.nan)
                    fallback = np.ma.filled(source["natural_barren_fallback_flag"][row0:row1, :], 255) == 1
                    from_barren = np.isfinite(from_barren_fraction) & (from_barren_fraction > 0)
                    ordinary = np.isfinite(crop) & ((crop - np.nan_to_num(from_barren_fraction)) > 1e-7)
                    residual = fallback & ((bits & np.uint16(1 << 15)) != 0)
                    provenance["ordinary_crop_active"][year_index, row0:row1, :] = ordinary
                    provenance["crop_from_numerical_barren_active"][year_index, row0:row1, :] = from_barren
                    provenance["residual_numerical_barren_active"][year_index, row0:row1, :] = residual
                    ordinary_count += int(ordinary.sum())
                    from_barren_count += int(from_barren.sum())
                    residual_count += int(residual.sum())
            counts.append({"year": int(years[year_index]), "class_active_cells": class_counts.tolist(), "ordinary_crop_cells": ordinary_count, "crop_from_numerical_barren_cells": from_barren_count, "residual_numerical_barren_cells": residual_count})

        union[:] = union_buffer
        target.title = "Version A v5 B0 bit-packed annual activity and provenance masks"
        target.history = f"created {datetime.now(timezone.utc).isoformat()}"
        target.monthly_activity_encoding = "For month t, use class_activity_bits[month_to_year_index[t]]; annual Cv is constant within each year."
        target.class_order = first["veg_class"].class_names
        target.source_files = "|".join(str(path.resolve()) for path in paths)

    manifest = {
        "schema_version": 1,
        "status": "B0_activity_masks_complete",
        "encoding": "uint16 bit-packed classes; monthly mask normalized through month_to_year_index",
        "years": counts,
        "union_class_active_cells": [int(np.count_nonzero(union_buffer & np.uint16(1 << i))) for i in range(16)],
        "output": {"path": str(args.output.resolve()), "sha256": sha256(args.output)},
        "sources": [{"path": str(path.resolve()), "sha256": sha256(path)} for path in paths],
    }
    args.manifest.write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
