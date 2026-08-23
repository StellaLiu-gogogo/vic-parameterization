"""Shared input loading for the dam pipeline.

Keeps the domain, routing and discharge readers in one place so the build,
audit and comparison tools cannot drift apart on how they resolve the grid.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

from vic_parameter.dams.service import build_downstream_index, mean_discharge

#: VIC compares parameter-file coordinates against the domain file with this
#: absolute tolerance (``check_domain_info.c``).
COORDINATE_TOLERANCE = 0.01


@dataclass(frozen=True)
class DamGrid:
    """The 5 arcmin grid the dam parameters are built on.

    ``id_map`` is already blanked outside ``mask`` and is what the parameter
    file must carry; ``next_flat`` is the resolved downstream index.
    """

    mask: np.ndarray
    lat: np.ndarray
    lon: np.ndarray
    area: np.ndarray
    id_map: np.ndarray
    next_flat: np.ndarray

    @property
    def shape(self) -> tuple[int, int]:
        return self.mask.shape

    @property
    def n_active(self) -> int:
        return int(self.mask.sum())


def _read(path: Path, name: str) -> np.ndarray:
    with Dataset(str(path)) as nc:
        variable = nc.variables[name]
        variable.set_auto_mask(False)
        return np.asarray(variable[:])


def load_domain_mask(domain_nc: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return ``(mask, lat, lon, area)`` from the VIC domain file."""
    with Dataset(str(domain_nc)) as nc:
        for name in ("mask", "lat", "lon"):
            nc.variables[name].set_auto_mask(False)
        raw = np.asarray(nc.variables["mask"][:], dtype=np.float64)
        lat = np.asarray(nc.variables["lat"][:], dtype=np.float64)
        lon = np.asarray(nc.variables["lon"][:], dtype=np.float64)
        if "area" in nc.variables:
            nc.variables["area"].set_auto_mask(False)
            area = np.asarray(nc.variables["area"][:], dtype=np.float64)
        else:
            area = np.ones_like(raw)
    return np.nan_to_num(raw, nan=0.0) == 1, lat, lon, np.nan_to_num(area, nan=0.0)


def load_grid(
    domain_nc: Path,
    routing_nc: Path,
    *,
    downstream_var: str = "downstream",
    cell_id_var: str = "downstream_id",
) -> DamGrid:
    """Assemble the grid from the domain and routing parameter files.

    The routing file's coordinates are slightly rounded relative to the domain
    file.  They are required to agree within :data:`COORDINATE_TOLERANCE`, but
    the domain file's own coordinates are the ones carried forward, so the
    parameter file matches the domain exactly rather than merely closely.
    """
    mask, lat, lon, area = load_domain_mask(domain_nc)
    routing_lat = _read(routing_nc, "lat").astype(np.float64)
    routing_lon = _read(routing_nc, "lon").astype(np.float64)
    if routing_lat.shape != lat.shape or routing_lon.shape != lon.shape:
        raise ValueError(
            f"routing grid {routing_lat.shape, routing_lon.shape} does not match "
            f"the domain grid {lat.shape, lon.shape}"
        )
    offset = max(np.abs(routing_lat - lat).max(), np.abs(routing_lon - lon).max())
    if offset > COORDINATE_TOLERANCE:
        raise ValueError(
            f"routing grid differs from the domain grid by {offset:.4f} degrees, "
            f"beyond VIC's tolerance of {COORDINATE_TOLERANCE}"
        )

    downstream = _read(routing_nc, downstream_var).astype(np.float64)
    cell_id = _read(routing_nc, cell_id_var).astype(np.float64)
    downstream = np.where(downstream > 0, downstream, np.nan)
    cell_id = np.where(cell_id > 0, cell_id, np.nan)
    id_map, next_flat = build_downstream_index(downstream, cell_id, mask)
    return DamGrid(mask, lat, lon, area, id_map, next_flat)


def load_discharge(path: Path, variable: str = "OUT_DISCHARGE") -> np.ndarray:
    """Long-term mean discharge, accumulated in time blocks.

    A 5 arcmin monthly discharge file is ~11 GB; reading it whole and letting a
    float64 mean allocate on top of it is enough to get the process killed.
    Blocks of twelve steps keep the footprint at a few hundred MB, and a 2D
    input -- a cached climatology -- is passed straight through.
    """
    with Dataset(str(path)) as nc:
        variable_nc = nc.variables[variable]
        variable_nc.set_auto_mask(False)
        fill = getattr(variable_nc, "_FillValue", None)
        if variable_nc.ndim == 2:
            return mean_discharge(np.asarray(variable_nc[:], dtype=np.float64), fill)

        n_time, ny, nx = variable_nc.shape
        total = np.zeros((ny, nx))
        count = np.zeros((ny, nx))
        for start in range(0, n_time, 12):
            block = np.asarray(variable_nc[start : start + 12, :, :], dtype=np.float64)
            good = np.isfinite(block)
            if fill is not None and np.isfinite(fill) and float(fill) > 1e30:
                good &= block < float(fill) * 0.5
            total += np.where(good, block, 0.0).sum(axis=0)
            count += good.sum(axis=0)
    return np.where(count > 0, total / np.maximum(count, 1), np.nan)


def snap_to_grid(
    lat_values: np.ndarray, lon_values: np.ndarray, lat: np.ndarray, lon: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Nearest grid indices for a set of dam coordinates."""
    rows = np.abs(lat[None, :] - np.asarray(lat_values)[:, None]).argmin(axis=1)
    cols = np.abs(lon[None, :] - np.asarray(lon_values)[:, None]).argmin(axis=1)
    return rows, cols
