#!/usr/bin/env python3
"""Build 2003-2022 dynamic and static products from annual monthly files."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np
import xarray as xr

from vic_parameter.modis.continuous import CONTINUOUS_PRODUCTS
from vic_parameter.modis.tile_year import PRODUCT_KEYS
from vic_parameter.netcdf import write_netcdf_atomic
from vic_parameter.vegetation_qa import vegetation_field_report


def _annual_to_time(dataset: xr.Dataset, year: int) -> xr.Dataset:
    months = dataset.month.values.astype(int)
    if not np.array_equal(months, np.arange(1, 13)):
        raise ValueError(f"{year} does not contain canonical months 1..12")
    dates = np.array(
        [np.datetime64(f"{year:04d}-{month:02d}-01") for month in months]
    )
    return (
        dataset.assign_coords(time=("month", dates))
        .swap_dims({"month": "time"})
        .drop_vars("month")
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--product", choices=sorted(PRODUCT_KEYS), required=True)
    parser.add_argument("--pilot-2003", type=Path, required=True)
    parser.add_argument("--annual-dir", type=Path, required=True)
    parser.add_argument("--dynamic-output", type=Path, required=True)
    parser.add_argument("--static-output", type=Path, required=True)
    parser.add_argument("--map-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    for path in (
        args.dynamic_output, args.static_output, args.map_dir, args.report
    ):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")

    variable = CONTINUOUS_PRODUCTS[PRODUCT_KEYS[args.product]].output_name
    paths = {2003: args.pilot_2003}
    for year in range(2004, 2023):
        paths[year] = (
            args.annual_dir / f"{args.product}_{year}_h18v03_monthly.nc"
        )
    missing = [str(path) for path in paths.values() if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing annual products: {missing}")

    pieces = []
    source_observations = {}
    for year, path in paths.items():
        with xr.open_dataset(path) as source:
            if int(source.attrs["year"]) != year:
                raise ValueError(f"Year attribute mismatch in {path}")
            source_observations[str(year)] = int(source.attrs["source_observations"])
            pieces.append(_annual_to_time(source.load(), year))
    dynamic = xr.concat(pieces, dim="time", join="exact").sortby("time")
    expected_time = np.arange(
        np.datetime64("2003-01"), np.datetime64("2023-01"), dtype="datetime64[M]"
    )
    if not np.array_equal(dynamic.time.values.astype("datetime64[M]"), expected_time):
        raise ValueError("Dynamic product is not a continuous 2003-2022 monthly series")
    dynamic.attrs.update(
        title=f"2003-2022 dynamic monthly class-conditioned {args.product}",
        temporal_form="dynamic monthly vegetation history",
        source_years="2003-2022",
        static_weighting="weighted_subcell_days across source years",
    )

    static_vars = {}
    for tier in ("strict", "usable"):
        field = dynamic[f"{variable}_{tier}"]
        support_name = f"weighted_subcell_days_{tier}"
        days_name = f"valid_temporal_days_{tier}"
        support = dynamic[support_name].where(np.isfinite(field), 0)
        denominator = support.groupby("time.month").sum("time")
        numerator = (field.fillna(0) * support).groupby("time.month").sum("time")
        static_vars[f"{variable}_{tier}"] = xr.where(
            denominator > 0, numerator / denominator, np.nan
        ).astype("float32")
        static_vars[support_name] = denominator.astype("float32")
        static_vars[days_name] = dynamic[days_name].groupby("time.month").sum(
            "time", skipna=True
        ).astype("float32")
        static_vars[f"valid_year_count_{tier}"] = np.isfinite(field).groupby(
            "time.month"
        ).sum("time").astype("uint8")
    static = xr.Dataset(
        static_vars,
        attrs={
            "title": f"2003-2022 static monthly climatology of {args.product}",
            "temporal_form": "static 12-month vegetation climatology",
            "climatology_weighting": "weighted_subcell_days across source years",
            "source_start": "2003-01-01",
            "source_end": "2022-12-01",
        },
    )

    monthly_reports = []
    for month in range(1, 13):
        item = {"month": month}
        for tier in ("strict", "usable"):
            item[tier] = vegetation_field_report(
                static[f"{variable}_{tier}"].sel(month=month),
                variable=variable,
            )
        monthly_reports.append(item)

    args.map_dir.mkdir(parents=True, exist_ok=False)
    projection = ccrs.PlateCarree()
    field = static[f"{variable}_usable"]
    finite = field.values[np.isfinite(field.values)]
    lower = float(np.quantile(finite, 0.02))
    upper = float(np.quantile(finite, 0.98))
    extent = [
        float(field.lon.min()), float(field.lon.max()),
        float(field.lat.min()), float(field.lat.max()),
    ]
    for month in range(1, 13):
        figure, axes = plt.subplots(
            4, 4, figsize=(15, 13), subplot_kw={"projection": projection},
            constrained_layout=True,
        )
        mesh = None
        for veg_class, axis in enumerate(axes.flat, start=1):
            mesh = axis.pcolormesh(
                field.lon, field.lat,
                field.sel(month=month, veg_class=veg_class),
                shading="nearest", cmap="viridis", vmin=lower, vmax=upper,
                transform=projection,
            )
            axis.coastlines(resolution="110m", linewidth=0.4)
            axis.set_extent(extent, crs=projection)
            axis.set_title(f"VIC class {veg_class}")
        figure.colorbar(mesh, ax=axes, shrink=0.55, label=variable)
        figure.suptitle(
            f"{args.product} 2003-2022 static climatology month {month:02d}; usable"
        )
        figure.savefig(
            args.map_dir / f"{args.product}_static_month_{month:02d}.png", dpi=160
        )
        plt.close(figure)

    write_netcdf_atomic(dynamic, args.dynamic_output)
    write_netcdf_atomic(static, args.static_output)
    report = {
        "product": args.product,
        "variable": variable,
        "source_observations_by_year": source_observations,
        "dynamic_months": int(dynamic.sizes["time"]),
        "static_months": int(static.sizes["month"]),
        "static_monthly_qa": monthly_reports,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.report.with_suffix(args.report.suffix + ".partial")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    temporary.replace(args.report)
    dynamic.close()
    static.close()
    print(json.dumps({"product": args.product, "dynamic_months": 240}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
