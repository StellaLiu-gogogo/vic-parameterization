"""Faithful Python reproduction of the Nauta VIC-MPR soil transfer chain.

This module intentionally preserves the equations that were *executed* by the
historical workflow, including choices that differ from the newer SoilGrids 2
route in this repository.  It is therefore a reproducibility baseline, not a
silent correction of the historical method.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from netCDF4 import Dataset
import numpy as np
from scipy.sparse import csr_matrix
import xarray as xr


SOURCE_DEPTH_BOUNDS_M = np.array([0.0, 0.05, 0.15, 0.30, 0.60, 1.00, 2.00])
TARGET_DEPTH_BOUNDS_M = np.array([0.0, 0.30, 1.00, 2.00])
TARGET_RESOLUTION_DEGREES = 1.0 / 12.0


def snap_roundoff_below_lower_bound(
    values: np.ndarray,
    lower_bound: float,
    *,
    atol: float = 1.0e-12,
) -> tuple[np.ndarray, int]:
    """Snap machine-roundoff excursions below a proven analytical bound.

    Values farther than ``atol`` below the bound are scientific violations and
    fail closed. Values within tolerance are set exactly to the bound so strict
    downstream comparisons do not interpret floating-point noise as a reversal.
    """
    result = np.asarray(values, dtype=np.float64).copy()
    finite = np.isfinite(result)
    if np.any(finite & (result < lower_bound - atol)):
        minimum = float(result[finite].min())
        raise ValueError(
            f"Value {minimum} is substantively below lower bound {lower_bound}"
        )
    affected = finite & (result < lower_bound)
    result[affected] = lower_bound
    return result, int(np.count_nonzero(affected))


@dataclass(frozen=True)
class NautaMprParameters:
    """Constants from the parameter namelist used by Nauta's successful jobs."""

    gravity: float = 0.0980665
    gamma_depth_sl2: float = 0.5
    ks_intercept: float = -0.6
    ks_sand: float = 0.0126
    ks_clay: float = -0.0064
    ks_unit: float = 612.0
    b_intercept: float = 3.10
    b_clay: float = 0.157
    b_sand: float = -0.003
    phi_s_intercept: float = 1.54
    phi_s_sand: float = -0.0095
    phi_s_silt: float = 0.0063
    theta_s_intercept: float = 50.5
    theta_s_sand: float = -0.142
    theta_s_clay: float = -0.037
    phi_wp_kpa: float = 1600.0
    phi_fc_kpa: float = 33.0
    phi_cr_kpa: float = 100.0
    residual_pressure_kpa: float = 1_000_000.0
    bubble_intercept: float = 4.3
    bubble_expt: float = 0.32
    d1_gamma: float = 2.0
    d2_gamma: float = 2.0
    d3_gamma: float = 0.9
    d4: float = 2.0
    very_small: float = 1.0e-16


def coordinate_bounds(centres: np.ndarray) -> np.ndarray:
    """Infer cell bounds exactly as required for MPR overlap weighting."""
    values = np.asarray(centres, dtype=np.float64)
    if values.ndim != 1 or values.size < 2:
        raise ValueError("Coordinate centres must be a one-dimensional array")
    if not np.all(np.diff(values) > 0):
        raise ValueError("Coordinate centres must be strictly increasing")
    midpoints = (values[:-1] + values[1:]) / 2.0
    result = np.empty((values.size, 2), dtype=np.float64)
    result[:-1, 1] = midpoints
    result[1:, 0] = midpoints
    result[0, 0] = values[0] - (values[1] - values[0]) / 2.0
    result[-1, 1] = values[-1] + (values[-1] - values[-2]) / 2.0
    return result


def regular_target_grid(
    west: float,
    east: float,
    south: float,
    north: float,
    *,
    resolution: float = TARGET_RESOLUTION_DEGREES,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Construct an edge-aligned VIC 5 arc-minute target grid."""
    if not (-180.0 <= west < east <= 180.0 and -90.0 <= south < north <= 90.0):
        raise ValueError("Tile bounds must be ordered and remain inside lon/lat limits")
    nx_float = (east - west) / resolution
    ny_float = (north - south) / resolution
    nx, ny = int(round(nx_float)), int(round(ny_float))
    if not np.isclose(nx_float, nx, atol=1.0e-9) or not np.isclose(
        ny_float, ny, atol=1.0e-9
    ):
        raise ValueError("Tile bounds must align with the target resolution")
    lon_bounds = np.column_stack(
        (west + np.arange(nx) * resolution, west + np.arange(1, nx + 1) * resolution)
    )
    lat_bounds = np.column_stack(
        (south + np.arange(ny) * resolution, south + np.arange(1, ny + 1) * resolution)
    )
    return lat_bounds.mean(axis=1), lon_bounds.mean(axis=1), lat_bounds, lon_bounds


def overlap_matrix(target_bounds: np.ndarray, source_bounds: np.ndarray) -> np.ndarray:
    """Return target-by-source interval overlaps without spherical weighting."""
    target = np.asarray(target_bounds, dtype=np.float64)
    source = np.asarray(source_bounds, dtype=np.float64)
    if target.ndim != 2 or source.ndim != 2 or target.shape[1] != 2 or source.shape[1] != 2:
        raise ValueError("Bounds must have shape (cell, 2)")
    lower = np.maximum(target[:, None, 0], source[None, :, 0])
    upper = np.minimum(target[:, None, 1], source[None, :, 1])
    return np.maximum(upper - lower, 0.0)


def _weighted_sum_2d(values: np.ndarray, wy: np.ndarray, wx: np.ndarray) -> np.ndarray:
    latitude_reduced = csr_matrix(wy) @ values
    return (csr_matrix(wx) @ latitude_reduced.T).T


def _weighted_sum_3d(
    values: np.ndarray, wz: np.ndarray, wy: np.ndarray, wx: np.ndarray
) -> np.ndarray:
    depth_reduced = np.tensordot(wz, values, axes=(1, 0))
    return np.stack(
        [_weighted_sum_2d(layer, wy, wx) for layer in depth_reduced], axis=0
    )


def mpr_mean(
    values: np.ndarray,
    wy: np.ndarray,
    wx: np.ndarray,
    *,
    wz: np.ndarray | None = None,
    power: float = 1.0,
) -> np.ndarray:
    """Apply MPR's missing-aware weighted generalized mean.

    ``power=1`` is the arithmetic mean and ``power=-1`` is the harmonic mean.
    The weights are geometric coordinate overlaps, matching the audited MPR
    implementation; no cosine-latitude area factor is introduced.
    """
    data = np.asarray(values, dtype=np.float64)
    if data.ndim not in (2, 3) or (data.ndim == 3) != (wz is not None):
        raise ValueError("2-D values need wy/wx; 3-D values also need wz")
    valid = np.isfinite(data)
    if power == 0.0:
        if np.any(valid & (data <= 0)):
            raise ValueError("Geometric means require positive values")
        transformed = np.where(valid, np.log(data), 0.0)
    else:
        if power < 0.0 and np.any(valid & (data <= 0)):
            raise ValueError("Negative-power means require positive values")
        transformed = np.where(valid, data**power, 0.0)

    reducer = _weighted_sum_3d if data.ndim == 3 else _weighted_sum_2d
    if data.ndim == 3:
        numerator = reducer(transformed, wz, wy, wx)
        denominator = reducer(valid.astype(np.float64), wz, wy, wx)
    else:
        numerator = reducer(transformed, wy, wx)
        denominator = reducer(valid.astype(np.float64), wy, wx)
    average = np.divide(
        numerator,
        denominator,
        out=np.full_like(numerator, np.nan),
        where=denominator > 0,
    )
    if power == 0.0:
        return np.exp(average)
    return average ** (1.0 / power)


def mpr_standard_deviation(values: np.ndarray, wy: np.ndarray, wx: np.ndarray) -> np.ndarray:
    """Apply MPR's population standard deviation with overlap weights."""
    mean = mpr_mean(values, wy, wx)
    # Use E[x^2]-E[x]^2 so the operation remains vectorized across a tile.
    mean_square = mpr_mean(np.asarray(values, dtype=np.float64) ** 2.0, wy, wx)
    return np.sqrt(np.maximum(mean_square - mean**2.0, 0.0))


def nauta_native_transfer(
    sand_percent: np.ndarray,
    silt_percent: np.ndarray,
    clay_percent: np.ndarray,
    bulk_density_kg_m3: np.ndarray,
    *,
    parameters: NautaMprParameters = NautaMprParameters(),
) -> dict[str, np.ndarray]:
    """Evaluate the exact transfer functions in the successful stage-1 job."""
    sand, silt, clay, bulk = np.broadcast_arrays(
        np.asarray(sand_percent, dtype=np.float64),
        np.asarray(silt_percent, dtype=np.float64),
        np.asarray(clay_percent, dtype=np.float64),
        np.asarray(bulk_density_kg_m3, dtype=np.float64),
    )
    finite = np.isfinite(sand) & np.isfinite(silt) & np.isfinite(clay) & np.isfinite(bulk)
    p = parameters
    b = p.b_intercept + p.b_clay * clay + p.b_sand * sand
    ksat = p.ks_unit * 10.0 ** (p.ks_intercept + p.ks_sand * sand + p.ks_clay * clay)
    theta_s = (p.theta_s_intercept + p.theta_s_sand * sand + p.theta_s_clay * clay) / 100.0
    log_phi_s = p.phi_s_intercept + p.phi_s_sand * sand + p.phi_s_silt * silt

    # Historical-execution fidelity: the Nauta namelist used gravity/100 here.
    # This is 100 times smaller than the physical cm-H2O-to-kPa conversion stated
    # in its comment.  Correcting it would create a different sensitivity route.
    phi_s = (p.gravity / 100.0) * 10.0**log_phi_s
    theta_fc = theta_s * (p.phi_fc_kpa / phi_s) ** (-1.0 / b)
    theta_wp = theta_s * (p.phi_wp_kpa / phi_s) ** (-1.0 / b)
    theta_cr = theta_s * (p.phi_cr_kpa / phi_s) ** (-1.0 / b)
    residual = theta_s * (p.residual_pressure_kpa / phi_s) ** (-1.0 / b)
    expt = 2.0 * b + 3.0
    result = {
        "cosby_b": b,
        "Ksat_native": ksat,
        "porosity_native": theta_s,
        "phi_s_native": phi_s,
        "theta_fc_native": theta_fc,
        "theta_wp_native": theta_wp,
        "theta_cr_native": theta_cr,
        "resid_moist_native": residual,
        "expt_native": expt,
        "bubble_native": p.bubble_intercept + p.bubble_expt * expt,
        "quartz_native": sand / 100.0,
        "bulk_density_native": bulk,
        "soil_density_native": bulk / (1.0 - theta_s),
    }
    return {name: np.where(finite, value, np.nan) for name, value in result.items()}


def _window_indices(bounds: np.ndarray, lower: float, upper: float) -> np.ndarray:
    indices = np.flatnonzero((bounds[:, 1] > lower) & (bounds[:, 0] < upper))
    if indices.size == 0 or not np.array_equal(indices, np.arange(indices[0], indices[-1] + 1)):
        raise ValueError("Requested window is empty or non-contiguous")
    return indices


def _read_window(
    path: str | Path,
    variable: str,
    lat_target_bounds: np.ndarray,
    lon_target_bounds: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Read only source cells that overlap a target tile."""
    with Dataset(path) as source:
        lat = np.asarray(source.variables["lat"][:], dtype=np.float64)
        lon = np.asarray(source.variables["lon"][:], dtype=np.float64)
        lat_bounds = coordinate_bounds(lat)
        lon_bounds = coordinate_bounds(lon)
        iy = _window_indices(lat_bounds, lat_target_bounds[0, 0], lat_target_bounds[-1, 1])
        ix = _window_indices(lon_bounds, lon_target_bounds[0, 0], lon_target_bounds[-1, 1])
        field = source.variables[variable]
        selectors = {
            "lat": slice(int(iy[0]), int(iy[-1]) + 1),
            "lon": slice(int(ix[0]), int(ix[-1]) + 1),
        }
        key = tuple(selectors.get(dimension, slice(None)) for dimension in field.dimensions)
        values = np.ma.asarray(field[key], dtype=np.float64).filled(np.nan)
        wanted = [field.dimensions.index(name) for name in ("depth", "lat", "lon") if name in field.dimensions]
        values = np.transpose(values, wanted)
    return values, lat[iy], lon[ix]


def build_nauta_mpr_tile(
    inputs: Mapping[str, str | Path],
    *,
    west: float,
    east: float,
    south: float,
    north: float,
    parameters: NautaMprParameters = NautaMprParameters(),
) -> xr.Dataset:
    """Reproduce Nauta stage 1, stage 2, and VIC soil assembly for one tile."""
    required = {"clay", "sand", "silt", "bedrock", "bulk_density", "dem", "slope"}
    if missing := sorted(required - set(inputs)):
        raise ValueError(f"Missing Nauta predictor paths: {missing}")
    lat, lon, target_lat_bounds, target_lon_bounds = regular_target_grid(
        west, east, south, north
    )

    source_names = {
        "clay": "CLYPPT",
        "sand": "SNDPPT",
        "silt": "SLTPPT",
        "bedrock": "BDTICM",
        "bulk_density": "BLDFIE",
    }
    arrays: dict[str, np.ndarray] = {}
    source_lat = source_lon = None
    for logical_name, variable in source_names.items():
        values, current_lat, current_lon = _read_window(
            inputs[logical_name], variable, target_lat_bounds, target_lon_bounds
        )
        if source_lat is None:
            source_lat, source_lon = current_lat, current_lon
        elif not np.array_equal(source_lat, current_lat) or not np.array_equal(source_lon, current_lon):
            raise ValueError("Nauta SoilGrids predictor coordinates differ")
        arrays[logical_name] = values
    assert source_lat is not None and source_lon is not None
    wy = overlap_matrix(target_lat_bounds, coordinate_bounds(source_lat))
    wx = overlap_matrix(target_lon_bounds, coordinate_bounds(source_lon))
    wz = overlap_matrix(
        np.column_stack((TARGET_DEPTH_BOUNDS_M[:-1], TARGET_DEPTH_BOUNDS_M[1:])),
        np.column_stack((SOURCE_DEPTH_BOUNDS_M[:-1], SOURCE_DEPTH_BOUNDS_M[1:])),
    )

    native = nauta_native_transfer(
        arrays["sand"], arrays["silt"], arrays["clay"], arrays["bulk_density"],
        parameters=parameters,
    )
    arithmetic = {
        "porosity": "porosity_native",
        "expt": "expt_native",
        "bubble": "bubble_native",
        "quartz": "quartz_native",
        "bulk_density": "bulk_density_native",
        "soil_density": "soil_density_native",
        "theta_fc": "theta_fc_native",
        "resid_moist": "resid_moist_native",
    }
    fields = {
        name: mpr_mean(native[source], wy, wx, wz=wz)
        for name, source in arithmetic.items()
    }
    fields["Ksat"] = mpr_mean(native["Ksat_native"], wy, wx, wz=wz, power=-1.0)
    fields["Wpwp_FRACT"] = mpr_mean(
        native["theta_wp_native"] / native["porosity_native"], wy, wx, wz=wz
    )
    fields["Wcr_FRACT"] = mpr_mean(
        native["theta_cr_native"] / native["porosity_native"], wy, wx, wz=wz
    )
    # This ratio was formed during the downstream VIC assembly, after MPR
    # independently aggregated theta_fc and theta_s.
    fields["Wfc_FRACT"] = fields["theta_fc"] / fields["porosity"]

    # MPR applies DataArray limits immediately after the transfer function and
    # before upscaling (mo_mpr_data_array.F90:248-254).
    depth_sl2_native = np.clip(
        parameters.gamma_depth_sl2 * arrays["bedrock"] / 100.0, 0.3, 5.0
    )
    depth_sl2, depth_roundoff_snap_count = snap_roundoff_below_lower_bound(
        mpr_mean(depth_sl2_native, wy, wx), 0.3
    )
    bottom_porosity = native["porosity_native"][-1]
    depth_sl3_native = 0.1 / bottom_porosity
    depth_sl3 = mpr_mean(depth_sl3_native, wy, wx)
    d3_native = (
        parameters.d3_gamma
        * native["theta_fc_native"][-1]
        * depth_sl3_native
        * 1000.0
    )
    d3 = mpr_mean(d3_native, wy, wx)

    slope, slope_lat, slope_lon = _read_window(
        inputs["slope"], "slope_p", target_lat_bounds, target_lon_bounds
    )
    if not np.array_equal(source_lat, slope_lat) or not np.array_equal(source_lon, slope_lon):
        raise ValueError("Nauta slope grid differs from the SoilGrids predictor grid")
    d1_native = (
        1.0 / 10.0**parameters.d1_gamma
        * native["Ksat_native"][-1]
        * (slope / 100.0)
    )
    # Historical-execution fidelity: the successful stage-2 formula used
    # 1**D4, so D2 is numerically identical to D1 with the frozen gammas.
    d2_native = (
        1.0 / 1.0**parameters.d4
        * 1.0 / 10.0**parameters.d2_gamma
        * native["Ksat_native"][-1]
        * (slope / 100.0)
    )
    d1 = mpr_mean(np.clip(d1_native, 0.0001, 1.0), wy, wx, power=-1.0)
    d2 = mpr_mean(np.clip(d2_native, 0.0001, 1.0), wy, wx, power=-1.0)

    elevation, dem_lat, dem_lon = _read_window(
        inputs["dem"], "elevation", target_lat_bounds, target_lon_bounds
    )
    dem_wy = overlap_matrix(target_lat_bounds, coordinate_bounds(dem_lat))
    dem_wx = overlap_matrix(target_lon_bounds, coordinate_bounds(dem_lon))
    elev = mpr_mean(elevation, dem_wy, dem_wx)
    elev_std = mpr_standard_deviation(elevation, dem_wy, dem_wx)
    log_std = np.log(elev_std + parameters.very_small)
    infilt = np.clip(log_std / (log_std + 10.0), 0.01, 0.5)

    soil_depth = np.stack((np.full_like(depth_sl2, 0.3), depth_sl2, depth_sl3))
    max_moist = fields["porosity"] * soil_depth * 1000.0
    init_moist = fields["theta_fc"] * soil_depth * 1000.0
    coords = {"nlayer": np.array([1, 2, 3]), "lat": lat, "lon": lon}
    dataset = xr.Dataset(coords=coords)
    for name in (
        "porosity", "expt", "Ksat", "theta_fc", "bubble", "quartz",
        "bulk_density", "soil_density", "Wcr_FRACT", "Wpwp_FRACT",
        "Wfc_FRACT", "resid_moist",
    ):
        dataset[name] = (("nlayer", "lat", "lon"), fields[name])
    dataset["soil_depth"] = (("nlayer", "lat", "lon"), soil_depth)
    dataset["max_moist"] = (("nlayer", "lat", "lon"), max_moist)
    dataset["init_moist"] = (("nlayer", "lat", "lon"), init_moist)
    for name, values in {
        "infilt": infilt,
        "Ds": d1,
        "Dsmax": d2,
        "Ws": d3,
        "c": np.full_like(d3, parameters.d4),
        "elev": elev,
    }.items():
        dataset[name] = (("lat", "lon"), values)
    dataset.attrs.update(
        {
            "product_id": "nauta_mpr_reproduced_v1",
            "product_stage": "mpr_soil_tile",
            "route_family": "nauta_mpr_historical_execution_reproduction",
            "source_dataset": "SoilGrids 2017 filled predictors plus HydroSHEDS terrain",
            "spatial_aggregation": "MPR coordinate-overlap generalized mean; no spherical-area factor",
            "Ksat_aggregation": "harmonic generalized mean (p=-1)",
            "baseflow_aggregation": "harmonic generalized mean (p=-1)",
            "phi_s_execution_note": "historical namelist evaluated gravity/100 before 10**log_phi_s",
            "critical_moisture_definition": "Cosby retention evaluated at 100 kPa; not 0.7*field_capacity",
            "d2_execution_note": "historical successful stage used 1**D4; D2 equals D1 for frozen gammas",
            "vic_baseflow_option": "NIJSSEN2001",
            "baseflow_parameter_semantics": "Ds:D1; Dsmax:D2; Ws:D3; c:D4",
            "not_a_complete_vic_parameter_file": "true",
            "depth_layer2_roundoff_snap_count": depth_roundoff_snap_count,
            "depth_layer2_roundoff_snap_tolerance_m": 1.0e-12,
        }
    )
    return dataset
