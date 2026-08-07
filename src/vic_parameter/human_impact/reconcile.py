"""Conservative MODIS-MIRCA cropland area reconciliation."""

from __future__ import annotations

import numpy as np

from vic_parameter.landcover import remap_lctype2_to_vic14


LOW_VEGETATION_RAW = (6, 7, 8, 9, 10)
BARREN_RAW = 15
CROP_RAW = 12
SNAPSHOT_YEARS = (2000, 2005, 2010, 2015)


def interpolate_snapshots(
    year: int,
    snapshots: dict[int, np.ndarray],
    snapshot_years: tuple[int, ...] = SNAPSHOT_YEARS,
) -> tuple[np.ndarray, str]:
    if tuple(sorted(snapshots)) != snapshot_years:
        raise ValueError(f"snapshots must contain {snapshot_years}")
    if year <= snapshot_years[0]:
        anchor = snapshot_years[0]
        return np.asarray(snapshots[anchor], dtype=np.float32).copy(), f"hold_{anchor}"
    if year >= snapshot_years[-1]:
        anchor = snapshot_years[-1]
        return np.asarray(snapshots[anchor], dtype=np.float32).copy(), f"hold_{anchor}"
    for start, end in zip(snapshot_years[:-1], snapshot_years[1:]):
        if start <= year <= end:
            weight = (year - start) / (end - start)
            field = (1.0 - weight) * snapshots[start] + weight * snapshots[end]
            return np.asarray(field, dtype=np.float32), f"linear_{start}_{end}_weight_{weight:.1f}"
    raise AssertionError("unreachable snapshot interval")


def occupancy_targets(
    modis_crop: np.ndarray, ir_ha: np.ndarray, rf_ha: np.ndarray, cell_area_m2: np.ndarray
) -> dict[str, np.ndarray]:
    crop = np.asarray(modis_crop, dtype=np.float32)
    ir = np.asarray(ir_ha, dtype=np.float64)
    rf = np.asarray(rf_ha, dtype=np.float64)
    area_ha = np.asarray(cell_area_m2, dtype=np.float64) / 1.0e4
    if not (crop.shape == ir.shape == rf.shape == area_ha.shape):
        raise ValueError("occupancy input shapes differ")
    if np.any(crop < 0) or np.any(ir < 0) or np.any(rf < 0) or np.any(area_ha <= 0):
        raise ValueError("occupancy inputs must be nonnegative with positive cell area")
    lower = np.maximum(ir, rf) / area_ha
    upper = np.minimum(area_ha, ir + rf) / area_ha
    lower = np.clip(lower, 0, 1).astype(np.float32)
    upper = np.maximum(lower, np.clip(upper, 0, 1)).astype(np.float32)
    midpoint = lower + 0.5 * (upper - lower)
    return {
        "L": np.maximum(crop, lower),
        "M": np.maximum(crop, midpoint),
        "U": np.maximum(crop, upper),
        "mirca_lower_fraction": lower,
        "mirca_upper_fraction": upper,
    }


def reconcile_raw_classes(raw: np.ndarray, requested_crop: np.ndarray) -> dict[str, np.ndarray]:
    source = np.asarray(raw, dtype=np.float32)
    target = np.asarray(requested_crop, dtype=np.float32)
    if source.ndim != 3 or source.shape[0] != 16 or target.shape != source.shape[1:]:
        raise ValueError("expected raw (16, lat, lon) and matching crop target")
    if np.any(source < 0) or np.any(target < 0):
        raise ValueError("fractions must be nonnegative")
    output = source.copy()
    baseline_crop = source[CROP_RAW] + source[14]
    requested_increment = np.maximum(target - baseline_crop, 0).astype(np.float32)

    low_pool = np.sum(source[list(LOW_VEGETATION_RAW)], axis=0, dtype=np.float32)
    from_low = np.minimum(requested_increment, low_pool)
    scale = np.ones(low_pool.shape, dtype=np.float32)
    np.divide(low_pool - from_low, low_pool, out=scale, where=low_pool > 0)
    output[list(LOW_VEGETATION_RAW)] *= scale

    remaining = requested_increment - from_low
    from_barren = np.minimum(remaining, source[BARREN_RAW])
    output[BARREN_RAW] -= from_barren
    realized_increment = from_low + from_barren
    output[CROP_RAW] += realized_increment
    unmet = requested_increment - realized_increment

    mapped = remap_lctype2_to_vic14(output)
    terrestrial = np.sum(mapped, axis=0, dtype=np.float64)
    cv = np.full(mapped.shape, np.nan, dtype=np.float32)
    np.divide(mapped, terrestrial, out=cv, where=terrestrial > 0)
    return {
        "raw": output,
        "Cv": cv,
        "requested_increment": requested_increment,
        "realized_increment": realized_increment,
        "from_low_vegetation": from_low,
        "from_barren": from_barren,
        "unmet_increment": unmet,
    }
