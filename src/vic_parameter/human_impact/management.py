"""MIRCA management fractions constrained later by a MODIS cropland master."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from netCDF4 import Dataset


def management_fractions(ir: np.ndarray, rf: np.ndarray) -> dict[str, np.ndarray]:
    irrigated = np.asarray(ir, dtype=np.float32)
    rainfed = np.asarray(rf, dtype=np.float32)
    if irrigated.shape != rainfed.shape or np.any(irrigated < 0) or np.any(rainfed < 0):
        raise ValueError("MIRCA ir/rf arrays must be nonnegative and have equal shape")
    total = irrigated.astype(np.float64) + rainfed.astype(np.float64)
    support = total > 0
    ir_fraction = np.full(irrigated.shape, np.nan, dtype=np.float32)
    rf_fraction = np.full(rainfed.shape, np.nan, dtype=np.float32)
    np.divide(irrigated, total, out=ir_fraction, where=support)
    np.divide(rainfed, total, out=rf_fraction, where=support)
    return {
        "mirca_max_ir_ha": irrigated,
        "mirca_max_rf_ha": rainfed,
        "management_support": support.astype(np.int8),
        "irrigated_fraction": ir_fraction,
        "rainfed_fraction": rf_fraction,
    }


def read_to_domain(
    path: Path, domain_path: Path
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    with Dataset(domain_path) as domain:
        lat = np.asarray(domain["lat"][:], dtype=np.float64)
        lon = np.asarray(domain["lon"][:], dtype=np.float64)
        active = np.ma.filled(domain["mask"][:], 0).astype(np.int8) > 0
    with rasterio.open(path) as source:
        if source.shape != (2160, 4320) or source.crs is None or source.crs.to_epsg() != 4326:
            raise ValueError(f"unexpected MIRCA raster grid: {path}")
        expected_lon = np.array([source.xy(0, column)[0] for column in range(source.width)])
        source_lat = np.array([source.xy(row, 0)[1] for row in range(source.height)])
        if not np.allclose(lon, expected_lon, rtol=0, atol=1.0e-10):
            raise ValueError(f"MIRCA/domain longitude mismatch: {path}")
        selected = (source_lat >= lat.min() - 1.0e-10) & (source_lat <= lat.max() + 1.0e-10)
        if selected.sum() != lat.size or not np.allclose(source_lat[selected][::-1], lat, rtol=0, atol=1.0e-10):
            raise ValueError(f"MIRCA/domain latitude mismatch: {path}")
        values = source.read(1).astype(np.float32)[selected][::-1]
        # MIRCA versions inconsistently declare either 0 or -9 as nodata.
        # Zero is also the valid no-cropped-area value, so only negative
        # sentinels can be normalized safely.
        values[values < 0] = 0.0
    if np.any(active & ~np.isfinite(values)):
        raise ValueError(f"active MIRCA domain contains nodata: {path}")
    values[~active] = 0.0
    return lat, lon, values, active


def write_snapshot(
    path: Path,
    year: int,
    lat: np.ndarray,
    lon: np.ndarray,
    data: dict[str, np.ndarray],
    ir_source: Path,
    rf_source: Path,
) -> None:
    if path.exists():
        raise FileExistsError(f"refusing to overwrite {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + ".partial")
    with Dataset(partial, "w", format="NETCDF4") as output:
        output.createDimension("lat", lat.size)
        output.createDimension("lon", lon.size)
        output.createVariable("lat", "f8", ("lat",))[:] = lat
        output.createVariable("lon", "f8", ("lon",))[:] = lon
        compression = {"zlib": True, "complevel": 4, "shuffle": True, "fletcher32": True}
        for name in ("mirca_max_ir_ha", "mirca_max_rf_ha"):
            variable = output.createVariable(name, "f4", ("lat", "lon"), **compression)
            variable.units = "ha"
            variable[:] = data[name]
        for name in ("irrigated_fraction", "rainfed_fraction"):
            variable = output.createVariable(name, "f4", ("lat", "lon"), fill_value=np.nan, **compression)
            variable.units = "1"
            variable[:] = data[name]
        output.createVariable("management_support", "i1", ("lat", "lon"), **compression)[:] = data["management_support"]
        output.title = "MIRCA-OS official MMCAG management fractions for MODIS cropland constraint"
        output.year = year
        output.ir_source = str(ir_source.resolve())
        output.rf_source = str(rf_source.resolve())
        output.definition = "fractions from separate official annual max ir and max rf; not simultaneous area"
        output.production_role = "management composition only; absolute cropland area must come from MODIS LC_Type2 master"
        output.zero_support_policy = "fractions remain missing where max_ir + max_rf equals zero"
        output.source_nodata_policy = (
            "negative sentinels normalized to zero; source nodata=0 retained as valid no-cropped-area"
        )
    partial.replace(path)
