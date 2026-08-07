"""Extract auditable cropland scenarios from annual raw MODIS LC_Type2."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from netCDF4 import Dataset


SCENARIOS = {
    "crop_raw12": 0.0,
    "crop_raw12_plus_25pct_raw14": 0.25,
    "crop_raw12_plus_50pct_raw14": 0.50,
    "crop_raw12_plus_75pct_raw14": 0.75,
    "crop_raw12_plus_raw14": 1.0,
}


def extract_scenarios(class_fraction: np.ndarray, classes: np.ndarray) -> dict[str, np.ndarray]:
    fractions = np.ma.filled(class_fraction, np.nan).astype(np.float32)
    class_ids = np.asarray(classes)
    if fractions.ndim != 3 or fractions.shape[0] != class_ids.size:
        raise ValueError("class_fraction/classes shape mismatch")
    locations = {int(value): index for index, value in enumerate(class_ids)}
    if 12 not in locations or 14 not in locations:
        raise ValueError("LC_Type2 classes 12 and 14 are required")
    raw12 = fractions[locations[12]]
    raw14 = fractions[locations[14]]
    if np.any(np.isfinite(fractions) & ((fractions < 0) | (fractions > 1.00001))):
        raise ValueError("class fractions outside [0, 1]")
    output = {"crop_raw12": raw12, "crop_raw14": raw14}
    for name, share in SCENARIOS.items():
        if name != "crop_raw12":
            output[name] = raw12 + share * raw14
    return output


def build_year(source_path: Path, domain_path: Path) -> tuple[int, dict[str, np.ndarray]]:
    with Dataset(source_path) as source, Dataset(domain_path) as domain:
        lat = np.asarray(source["lat"][:], dtype=np.float64)
        lon = np.asarray(source["lon"][:], dtype=np.float64)
        domain_lat = np.asarray(domain["lat"][:], dtype=np.float64)
        domain_lon = np.asarray(domain["lon"][:], dtype=np.float64)
        coordinates_match = np.allclose(lat, domain_lat, rtol=0, atol=1.0e-10) and np.allclose(
            lon, domain_lon, rtol=0, atol=1.0e-10
        )
        if not coordinates_match:
            raise ValueError("MODIS and domain coordinates differ")
        data = extract_scenarios(source["class_fraction"][:], source["land_cover_class"][:])
        data["valid_fraction"] = np.ma.filled(source["valid_fraction"][:], np.nan).astype(np.float32)
        data["domain_mask"] = np.ma.filled(domain["mask"][:], 0).astype(np.int8)
        data["cell_area"] = np.ma.filled(domain["area"][:], np.nan).astype(np.float32)
        data["latitude"] = lat
        data["longitude"] = lon
        return int(source.getncattr("year")), data


def area_summary(data: dict[str, np.ndarray]) -> dict[str, float | int]:
    active = data["domain_mask"] > 0
    area = data["cell_area"].astype(np.float64)
    summary: dict[str, float | int] = {"active_domain_cells": int(active.sum())}
    names = ("crop_raw12", "crop_raw14", *[name for name in SCENARIOS if name != "crop_raw12"])
    for name in names:
        values = data[name]
        valid = active & np.isfinite(values) & np.isfinite(area)
        summary[f"{name}_valid_cells"] = int(valid.sum())
        summary[f"{name}_positive_cells"] = int(np.sum(valid & (values > 0)))
        summary[f"{name}_area_ha"] = float(np.sum(values[valid] * area[valid]) / 1.0e4)
    return summary


def write_year(path: Path, year: int, data: dict[str, np.ndarray], source_path: Path, domain_path: Path) -> None:
    if path.exists():
        raise FileExistsError(f"refusing to overwrite {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + ".partial")
    if partial.exists():
        raise FileExistsError(f"partial output exists: {partial}")
    with Dataset(partial, "w", format="NETCDF4") as output:
        output.createDimension("lat", data["latitude"].size)
        output.createDimension("lon", data["longitude"].size)
        output.createVariable("lat", "f8", ("lat",))[:] = data["latitude"]
        output.createVariable("lon", "f8", ("lon",))[:] = data["longitude"]
        compression = {"zlib": True, "complevel": 4, "shuffle": True, "fletcher32": True}
        for name in ("crop_raw12", "crop_raw14", *[n for n in SCENARIOS if n != "crop_raw12"], "valid_fraction"):
            variable = output.createVariable(name, "f4", ("lat", "lon"), **compression)
            variable.units = "1"
            variable[:] = data[name]
        output.createVariable("domain_mask", "i1", ("lat", "lon"), **compression)[:] = data["domain_mask"]
        area = output.createVariable("cell_area", "f4", ("lat", "lon"), **compression)
        area.units = "m2"
        area[:] = data["cell_area"]
        output.title = "Raw MODIS LC_Type2 cropland and mosaic-share diagnostics"
        output.year = year
        output.source_file = str(source_path.resolve())
        output.domain_file = str(domain_path.resolve())
        output.scientific_status = "diagnostic scenarios; no master cropland definition selected"
        output.class_axis_warning = (
            "variable names use zero-based MCD12Q1 raw IDs; VIC has only vegetation "
            "classes 1-14, with VIC 14=barren and no VIC class 0"
        )
    partial.replace(path)
