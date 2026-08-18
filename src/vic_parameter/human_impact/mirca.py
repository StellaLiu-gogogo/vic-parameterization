"""MIRCA-OS monthly management-area aggregation."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from netCDF4 import Dataset


MIRCA_NAME = re.compile(r"^MIRCA-OS_(?P<crop>.+)_(?P<year>\d{4})_(?P<system>ir|rf)\.nc$")
RICE_NAME = re.compile(r"^Rice_?[123]$")
GRID_STEP = 1.0 / 12.0


@dataclass(frozen=True)
class MircaFile:
    path: Path
    crop: str
    year: int
    system: str


def inventory_year(directory: Path, year: int) -> list[MircaFile]:
    records: list[MircaFile] = []
    for path in sorted(directory.glob("*.nc")):
        match = MIRCA_NAME.match(path.name)
        if match is None:
            raise ValueError(f"unrecognized MIRCA filename: {path.name}")
        file_year = int(match.group("year"))
        if file_year != year:
            raise ValueError(f"year mismatch in {path.name}: expected {year}")
        records.append(
            MircaFile(path, match.group("crop"), file_year, match.group("system"))
        )
    counts = {system: sum(r.system == system for r in records) for system in ("ir", "rf")}
    rice = {
        system: sum(r.system == system and RICE_NAME.match(r.crop) is not None for r in records)
        for system in ("ir", "rf")
    }
    if counts != {"ir": 29, "rf": 28} or rice != {"ir": 3, "rf": 3}:
        raise ValueError(f"incomplete MIRCA year {year}: counts={counts}, rice={rice}")
    return records


def expand_calendar_months(area: np.ndarray, months: np.ndarray) -> tuple[np.ndarray, tuple[int, ...]]:
    """Reorder MIRCA's string-sorted month axis and restore omitted zero months."""
    month_ids = np.asarray(months, dtype=np.int16)
    if area.ndim != 3 or area.shape[0] != month_ids.size:
        raise ValueError("harvested_area/month shape mismatch")
    if len(np.unique(month_ids)) != month_ids.size or np.any((month_ids < 1) | (month_ids > 12)):
        raise ValueError(f"invalid MIRCA month labels: {month_ids.tolist()}")
    expanded = np.zeros((12, *area.shape[1:]), dtype=np.float32)
    expanded[month_ids - 1] = area
    missing = tuple(int(value) for value in sorted(set(range(1, 13)) - set(month_ids.tolist())))
    return expanded, missing


def aggregate_arrays(records: list[MircaFile]) -> dict[str, np.ndarray]:
    if not records:
        raise ValueError("no MIRCA files")
    monthly_ir: np.ndarray | None = None
    monthly_rf: np.ndarray | None = None
    monthly_paddy: np.ndarray | None = None
    latitude: np.ndarray | None = None
    longitude: np.ndarray | None = None

    for record in records:
        with Dataset(record.path) as dataset:
            raw_area = dataset.variables["harvested_area"][:]
            source_area = np.asarray(np.ma.filled(raw_area, 0), dtype=np.float32)
            if source_area.ndim != 3:
                raise ValueError(
                    f"unexpected harvested_area shape in {record.path}: {source_area.shape}"
                )
            area, _missing_months = expand_calendar_months(
                source_area, dataset.variables["month"][:]
            )
            if np.any(~np.isfinite(area)) or np.any(area < 0):
                raise ValueError(f"invalid harvested area in {record.path}")
            source_lat = np.asarray(dataset.variables["latitude"][:], dtype=np.float64)
            source_lon = np.asarray(dataset.variables["longitude"][:], dtype=np.float64)
            if source_lat.size != area.shape[1] or source_lon.size != area.shape[2]:
                raise ValueError(f"coordinate dimensions mismatch in {record.path}")
            if not (np.all(np.diff(source_lat) < 0) and np.all(np.diff(source_lon) > 0)):
                raise ValueError(f"unexpected coordinate direction in {record.path}")
            # MIRCA-OS NetCDF coordinates are near cell edges and differ between
            # ir/rf files. The distributed GeoTIFF geotransform defines standard
            # global 5-minute cell centres, while the array row order is identical.
            lat = 90.0 - GRID_STEP / 2.0 - np.arange(area.shape[1]) * GRID_STEP
            lon = -180.0 + GRID_STEP / 2.0 + np.arange(area.shape[2]) * GRID_STEP
            if np.max(np.abs(source_lat - lat)) > GRID_STEP or np.max(
                np.abs(source_lon - lon)
            ) > GRID_STEP:
                raise ValueError(f"coordinates incompatible with MIRCA GeoTIFF grid in {record.path}")
            if latitude is None:
                latitude, longitude = lat, lon
                monthly_ir = np.zeros_like(area)
                monthly_rf = np.zeros_like(area)
                monthly_paddy = np.zeros_like(area)
            elif not np.array_equal(lat, latitude) or not np.array_equal(lon, longitude):
                raise ValueError(f"coordinate mismatch in {record.path}")

            target = monthly_ir if record.system == "ir" else monthly_rf
            assert target is not None
            target += area
            if record.system == "ir" and RICE_NAME.match(record.crop) is not None:
                assert monthly_paddy is not None
                monthly_paddy += area

    assert monthly_ir is not None and monthly_rf is not None and monthly_paddy is not None
    assert latitude is not None and longitude is not None
    monthly_total = monthly_ir + monthly_rf
    peak_month = np.argmax(monthly_total, axis=0).astype(np.int8)
    gather = peak_month[np.newaxis, :, :]
    ir_at_total_peak = np.take_along_axis(monthly_ir, gather, axis=0)[0]
    rf_at_total_peak = np.take_along_axis(monthly_rf, gather, axis=0)[0]
    paddy_at_total_peak = np.take_along_axis(monthly_paddy, gather, axis=0)[0]
    return {
        "latitude": latitude,
        "longitude": longitude,
        "monthly_ir": monthly_ir,
        "monthly_rf": monthly_rf,
        "monthly_paddy": monthly_paddy,
        "max_simultaneous_total": monthly_total.max(axis=0),
        "max_ir": monthly_ir.max(axis=0),
        "max_rf": monthly_rf.max(axis=0),
        "max_paddy": monthly_paddy.max(axis=0),
        "total_peak_month": peak_month + 1,
        "ir_at_total_peak": ir_at_total_peak,
        "rf_at_total_peak": rf_at_total_peak,
        "paddy_at_total_peak": paddy_at_total_peak,
    }


def subset_latitude(data: dict[str, np.ndarray], south: float, north: float) -> dict[str, np.ndarray]:
    latitude = data["latitude"]
    selected = (latitude >= south) & (latitude <= north)
    if not np.any(selected):
        raise ValueError("latitude subset is empty")
    output: dict[str, np.ndarray] = {}
    for name, values in data.items():
        if name == "longitude":
            output[name] = values
        elif name == "latitude":
            output[name] = values[selected][::-1]
        elif values.ndim == 3:
            output[name] = values[:, selected, :][:, ::-1, :]
        else:
            output[name] = values[selected, :][::-1, :]
    return output


def write_annual(path: Path, year: int, data: dict[str, np.ndarray], sources: list[MircaFile]) -> None:
    if path.exists():
        raise FileExistsError(f"refusing to overwrite {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + ".partial")
    if partial.exists():
        raise FileExistsError(f"partial output exists: {partial}")
    lat = data["latitude"]
    lon = data["longitude"]
    with Dataset(partial, "w", format="NETCDF4") as dataset:
        dataset.createDimension("month", 12)
        dataset.createDimension("lat", lat.size)
        dataset.createDimension("lon", lon.size)
        dataset.createVariable("month", "i1", ("month",))[:] = np.arange(1, 13)
        dataset.createVariable("lat", "f8", ("lat",))[:] = lat
        dataset.createVariable("lon", "f8", ("lon",))[:] = lon
        compression = {"zlib": True, "complevel": 4, "shuffle": True, "fletcher32": True}
        for name in ("monthly_ir", "monthly_rf", "monthly_paddy"):
            variable = dataset.createVariable(name, "f4", ("month", "lat", "lon"), **compression)
            variable.units = "ha"
            variable[:] = data[name]
        for name in (
            "max_simultaneous_total", "max_ir", "max_rf", "max_paddy",
            "ir_at_total_peak", "rf_at_total_peak", "paddy_at_total_peak",
        ):
            variable = dataset.createVariable(name, "f4", ("lat", "lon"), **compression)
            variable.units = "ha"
            variable[:] = data[name]
        peak = dataset.createVariable("total_peak_month", "i1", ("lat", "lon"), **compression)
        peak.units = "month number"
        peak[:] = data["total_peak_month"]
        dataset.title = "MIRCA-OS management-area diagnostics for VIC 5 arc-minute domain"
        dataset.year = year
        dataset.source_definition = "sum subcrop monthly growing areas before taking annual maxima"
        dataset.paddy_definition = "irrigated Rice_1 + Rice_2 + Rice_3"
        dataset.coordinate_correction = (
            "standard 5-arcminute cell centres reconstructed from distributed "
            "MIRCA-OS GeoTIFF geotransform; NetCDF coordinate variables are edge-shifted"
        )
        dataset.month_axis_correction = (
            "source month labels reordered from lexical order; absent labelled months "
            "restored as zero growing area"
        )
        dataset.source_file_count = len(sources)
    partial.replace(path)
