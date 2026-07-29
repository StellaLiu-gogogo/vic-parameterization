#!/usr/bin/env python3
"""Build a topology-only VIC routing candidate from official 5′ HydroSHEDS DIR."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import netCDF4
import numpy as np
import rasterio

from vic_parameter.routing_upscale import ESRI_D8_OFFSETS


FILL_INT = -1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--direction", type=Path, required=True)
    parser.add_argument("--domain", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--compression-level", type=int, default=4)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    if partial.exists():
        raise FileExistsError(f"stale partial exists: {partial}")

    with netCDF4.Dataset(args.domain) as domain, rasterio.open(
        args.direction
    ) as source:
        lat = np.asarray(domain["lat"][:], dtype=np.float64)
        lon = np.asarray(domain["lon"][:], dtype=np.float64)
        mask_name = "mask" if "mask" in domain.variables else "run_cell"
        active = np.ma.filled(domain[mask_name][:], 0).astype(bool)
        if source.shape != active.shape:
            raise ValueError(
                f"direction {source.shape} and domain {active.shape} differ"
            )
        expected_left = lon[0] - np.median(np.diff(lon)) / 2
        expected_top = lat[-1] + np.median(np.diff(lat)) / 2
        if not np.isclose(source.bounds.left, expected_left) or not np.isclose(
            source.bounds.top, expected_top
        ):
            raise ValueError("direction and domain bounds are not aligned")

        # GeoTIFF rows are north-to-south; VIC latitude is ascending.
        direction = source.read(1)[::-1, :]
        nlat, nlon = active.shape
        id_grid = (
            np.arange(nlat, dtype=np.int64)[:, None] * nlon
            + np.arange(nlon, dtype=np.int64)[None, :]
            + 1
        )
        downstream_id = np.full(active.shape, FILL_INT, dtype=np.int32)
        downstream_id[active] = id_grid[active].astype(np.int32)
        downstream = np.full(active.shape, FILL_INT, dtype=np.int32)
        downstream[active] = downstream_id[active]
        status = np.full(active.shape, FILL_INT, dtype=np.int8)
        status[active] = 0  # self/outlet until a valid active target is found

        for code, (fine_drow, dcol) in ESRI_D8_OFFSETS.items():
            source_rows, source_cols = np.where(active & (direction == code))
            target_rows = source_rows - fine_drow
            target_cols = (source_cols + dcol) % nlon
            latitude_valid = (target_rows >= 0) & (target_rows < nlat)
            valid_indices = np.flatnonzero(latitude_valid)
            if valid_indices.size:
                sr = source_rows[valid_indices]
                sc = source_cols[valid_indices]
                tr = target_rows[valid_indices]
                tc = target_cols[valid_indices]
                target_active = active[tr, tc]
                downstream[sr[target_active], sc[target_active]] = downstream_id[
                    tr[target_active], tc[target_active]
                ]
                status[sr[target_active], sc[target_active]] = 1
                status[sr[~target_active], sc[~target_active]] = 2

        invalid_active = active & ~np.isin(
            direction, np.array([0, *ESRI_D8_OFFSETS], dtype=np.uint8)
        )
        if invalid_active.any():
            raise ValueError(
                f"{int(invalid_active.sum())} active cells have invalid DIR codes"
            )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    compression = {
        "zlib": True,
        "complevel": args.compression_level,
        "shuffle": True,
        "fletcher32": True,
    }
    with netCDF4.Dataset(partial, "w", format="NETCDF4") as out:
        out.createDimension("lat", lat.size)
        out.createDimension("lon", lon.size)
        out.createVariable("lat", "f8", ("lat",))[:] = lat
        out.createVariable("lon", "f8", ("lon",))[:] = lon
        out.createVariable(
            "downstream_id",
            "i4",
            ("lat", "lon"),
            fill_value=FILL_INT,
            **compression,
        )[:] = downstream_id
        out.createVariable(
            "downstream",
            "i4",
            ("lat", "lon"),
            fill_value=FILL_INT,
            **compression,
        )[:] = downstream
        out.createVariable(
            "link_status",
            "i1",
            ("lat", "lon"),
            fill_value=FILL_INT,
            **compression,
        )[:] = status
        out["lat"].units = "degrees_north"
        out["lon"].units = "degrees_east"
        out["link_status"].flag_values = np.array([0, 1, 2], dtype=np.int8)
        out["link_status"].flag_meanings = (
            "hydrosheds_sink_or_self valid_active_target target_outside_domain"
        )
        out.source_direction = str(args.direction.resolve())
        out.source_domain = str(args.domain.resolve())
        out.periodic_longitude = "true"
        out.scope = (
            "topology-only comparison candidate; not a complete VIC routing file"
        )
    os.replace(partial, args.output)
    print(
        f"active={int(active.sum())}; linked={int((status == 1).sum())}; "
        f"self={int((status == 0).sum())}; outside_domain={int((status == 2).sum())}"
    )


if __name__ == "__main__":
    main()
