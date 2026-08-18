"""Write daily VIC image-driver vegetation-history files from monthly fields."""

from __future__ import annotations

import calendar
from pathlib import Path

import numpy as np
from netCDF4 import Dataset


VARIABLES = ("lai", "fcanopy", "albedo")


def month_day_indices(year: int) -> list[tuple[int, int, int]]:
    """Return (month_index, first_day_index, stop_day_index) for a year."""
    result = []
    start = 0
    for month in range(1, 13):
        stop = start + calendar.monthrange(year, month)[1]
        result.append((month - 1, start, stop))
        start = stop
    return result


def source_time_index(year: int, month_index: int, observed_start: int = 2003) -> int | None:
    """Map a calendar month to the observed monthly series; None means climatology."""
    if not 0 <= month_index < 12:
        raise ValueError("month_index must be in 0..11")
    if year < observed_start:
        return None
    return (year - observed_start) * 12 + month_index


def _copy_coordinate(source: Dataset, target: Dataset, name: str, dtype: str) -> None:
    src = source.variables[name]
    dst = target.createVariable(name, dtype, (name,))
    dst[:] = src[:]
    for attr in src.ncattrs():
        if attr != "_FillValue":
            setattr(dst, attr, getattr(src, attr))


def write_daily_veghist_year(
    *,
    year: int,
    dynamic_paths: dict[str, str | Path],
    static_paths: dict[str, str | Path],
    dynamic_cv_path: str | Path,
    static_cv_path: str | Path,
    output: str | Path,
    observed_start: int = 2003,
    observed_end: int = 2022,
    row_block: int = 8,
) -> None:
    """Write one compressed daily file, repeating the appropriate monthly value.

    Years before ``observed_start`` use the 12-month climatologies. Observed
    years use their matching dynamic month. Years after ``observed_end`` are
    intentionally rejected rather than silently extrapolated.
    """
    if year > observed_end:
        raise ValueError(f"year {year} exceeds observed end {observed_end}")
    if row_block < 1:
        raise ValueError("row_block must be positive")
    if set(dynamic_paths) != set(VARIABLES) or set(static_paths) != set(VARIABLES):
        raise ValueError(f"paths must contain exactly {VARIABLES}")

    dynamic = {name: Dataset(path) for name, path in dynamic_paths.items()}
    static = {name: Dataset(path) for name, path in static_paths.items()}
    dynamic_cv = Dataset(dynamic_cv_path)
    static_cv = Dataset(static_cv_path)
    try:
        reference = dynamic["lai"]
        nveg = len(reference.dimensions["veg_class"])
        nlat = len(reference.dimensions["lat"])
        nlon = len(reference.dimensions["lon"])
        for collection in (dynamic, static):
            for name, root in collection.items():
                if len(root.dimensions["veg_class"]) != nveg:
                    raise ValueError(f"veg_class mismatch in {name}")
                if len(root.dimensions["lat"]) != nlat or len(root.dimensions["lon"]) != nlon:
                    raise ValueError(f"grid mismatch in {name}")

        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        if output.exists():
            raise FileExistsError(f"refusing to overwrite {output}")

        ndays = 366 if calendar.isleap(year) else 365
        if year < observed_start:
            fallback_mask = np.asarray(static_cv["cv_barren_fallback_flag"][:]) == 1
        else:
            fallback_mask = (
                np.asarray(dynamic_cv["cv_barren_fallback_flag"][year - observed_start]) == 1
            )
        with Dataset(output, "w", format="NETCDF4") as dst:
            dst.createDimension("time", ndays)
            dst.createDimension("veg_class", nveg)
            dst.createDimension("lat", nlat)
            dst.createDimension("lon", nlon)
            time = dst.createVariable("time", "f8", ("time",))
            time[:] = np.arange(ndays, dtype=np.float64)
            time.units = f"days since {year:04d}-01-01 00:00:00"
            time.calendar = "standard"
            time.long_name = "time"
            _copy_coordinate(reference, dst, "veg_class", "i2")
            _copy_coordinate(reference, dst, "lat", "f8")
            _copy_coordinate(reference, dst, "lon", "f8")

            outputs = {}
            for name in VARIABLES:
                src_var = dynamic[name].variables[name]
                fill = getattr(src_var, "_FillValue", np.float32(np.nan))
                out = dst.createVariable(
                    name,
                    "f4",
                    ("time", "veg_class", "lat", "lon"),
                    fill_value=fill,
                    zlib=True,
                    complevel=4,
                    shuffle=True,
                    chunksizes=(31, 1, min(row_block, nlat), nlon),
                )
                for attr in src_var.ncattrs():
                    if attr != "_FillValue":
                        setattr(out, attr, getattr(src_var, attr))
                outputs[name] = out

            for month_index, day_start, day_stop in month_day_indices(year):
                dyn_index = source_time_index(year, month_index, observed_start)
                for name in VARIABLES:
                    root = static[name] if dyn_index is None else dynamic[name]
                    index = month_index if dyn_index is None else dyn_index
                    src = root.variables[name]
                    for veg in range(nveg):
                        for row_start in range(0, nlat, row_block):
                            row_stop = min(row_start + row_block, nlat)
                            block = np.ma.filled(
                                src[index, veg, row_start:row_stop, :], np.nan
                            ).astype(np.float32)
                            if veg == 13:
                                fallback = fallback_mask[row_start:row_stop, :]
                                bare_value = {"lai": 0.0, "fcanopy": 0.0, "albedo": 0.2}[name]
                                block[fallback] = bare_value
                            repeated = np.broadcast_to(
                                block,
                                (day_stop - day_start, row_stop - row_start, nlon),
                            )
                            outputs[name][day_start:day_stop, veg, row_start:row_stop, :] = repeated

            dst.title = "Daily VIC vegetation-history forcing from monthly MODIS VIC14 products"
            dst.year = year
            dst.observed_period = f"{observed_start}-{observed_end}"
            dst.temporal_rule = (
                "monthly value repeated for every day; no interpolation between months"
            )
            dst.backcast_rule = (
                f"years before {observed_start} repeat the 2003-2022 monthly climatology; "
                "no interannual trend"
            )
            dst.cv_barren_fallback_source = str(
                Path(static_cv_path if year < observed_start else dynamic_cv_path).resolve()
            )
            dst.cv_barren_fallback_canopy = (
                "VIC class 14 only: LAI=0, fcanopy=0, albedo=0.2 where "
                "cv_barren_fallback_flag=1"
            )
            dst.product_status = "candidate pending VIC initialization and strict-energy smoke tests"
    finally:
        for root in [*dynamic.values(), *static.values(), dynamic_cv, static_cv]:
            root.close()
