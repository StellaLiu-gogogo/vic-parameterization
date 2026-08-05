"""Parameter-level comparison of FAO/WISE lookup and SoilGrids Cosby tiles."""

from __future__ import annotations

import numpy as np
import xarray as xr


VARIABLE_PAIRS = {
    "sand_percent": ("sand", "sand_percent"),
    "silt_percent": ("silt", "silt_percent"),
    "clay_percent": ("clay", "clay_percent"),
    "bulk_density": ("bulk_density", "bulk_density"),
    "Ksat": ("Ksat", "Ksat"),
    "porosity": ("porosity", "porosity"),
    "theta_fc": ("theta_fc", "theta_fc"),
    "theta_wp": ("theta_wp", "theta_wp"),
    "cosby_b": ("cosby_b", "cosby_b"),
    "expt": ("expt", "expt"),
    "quartz": ("quartz", "quartz"),
    "bubble": ("bubble", "bubble"),
    "Wpwp_FRACT": ("Wpwp_FRACT", "Wpwp_FRACT"),
}


def _statistics(reference: np.ndarray, candidate: np.ndarray) -> dict[str, object]:
    valid = np.isfinite(reference) & np.isfinite(candidate)
    x = reference[valid]
    y = candidate[valid]
    if not x.size:
        return {"count": 0, "bias": None, "mae": None, "rmse": None, "correlation": None}
    correlation = None
    if x.size > 1 and np.std(x) > 0 and np.std(y) > 0:
        correlation = float(np.corrcoef(x, y)[0, 1])
    difference = y - x
    return {
        "count": int(x.size),
        "bias": float(np.mean(difference)),
        "mae": float(np.mean(np.abs(difference))),
        "rmse": float(np.sqrt(np.mean(difference**2))),
        "correlation": correlation,
    }


def compare_tiles(
    fao_wise: xr.Dataset,
    soilgrids: xr.Dataset,
    *,
    coordinate_tolerance: float = 1e-6,
) -> dict[str, object]:
    """Compare common 5-minute cells without interpolation."""
    aligned_fao = fao_wise.sel(
        lat=soilgrids.lat,
        lon=soilgrids.lon,
        method="nearest",
        tolerance=coordinate_tolerance,
    )
    lat_error = float(np.max(np.abs(np.asarray(aligned_fao.lat) - np.asarray(soilgrids.lat))))
    lon_error = float(np.max(np.abs(np.asarray(aligned_fao.lon) - np.asarray(soilgrids.lon))))
    if lat_error > coordinate_tolerance or lon_error > coordinate_tolerance:
        raise ValueError("Tiles do not share the same 5-minute cell centres")

    active = np.asarray(aligned_fao.get("active_mask", xr.ones_like(aligned_fao["Ksat"])))
    if active.ndim == 2:
        active = np.broadcast_to(active, np.asarray(aligned_fao["Ksat"]).shape)
    active = active.astype(bool)
    fao_depth = np.where(active, np.asarray(aligned_fao["depth"]), np.nan)
    fao_depth_summary = [
        {
            "layer_index": layer,
            "mean_m": float(np.nanmean(fao_depth[layer])),
            "minimum_m": float(np.nanmin(fao_depth[layer])),
            "maximum_m": float(np.nanmax(fao_depth[layer])),
        }
        for layer in range(fao_depth.shape[0])
    ]
    variables: dict[str, object] = {}
    for output_name, (fao_name, soilgrids_name) in VARIABLE_PAIRS.items():
        reference = np.where(active, np.asarray(aligned_fao[fao_name]), np.nan)
        candidate = np.where(active, np.asarray(soilgrids[soilgrids_name]), np.nan)
        variables[output_name] = {
            "all_layers": _statistics(reference, candidate),
            "by_layer": [
                {"layer_index": layer, **_statistics(reference[layer], candidate[layer])}
                for layer in range(reference.shape[0])
            ],
        }

    fao_ratio = np.asarray(aligned_fao["theta_fc"]) / np.asarray(aligned_fao["porosity"])
    sg_ratio = np.asarray(soilgrids["theta_fc"]) / np.asarray(soilgrids["porosity"])
    wcr = {
        "raw_semantics_not_directly_comparable": {
            "fao_wise_multiplier": 0.8,
            "soilgrids_multiplier": 0.7,
        },
        "common_multiplier_0.7": _statistics(
            np.where(active, 0.7 * fao_ratio, np.nan),
            np.where(active, 0.7 * sg_ratio, np.nan),
        ),
        "common_multiplier_0.8": _statistics(
            np.where(active, 0.8 * fao_ratio, np.nan),
            np.where(active, 0.8 * sg_ratio, np.nan),
        ),
    }
    return {
        "schema_version": 1,
        "comparison_scope": "common VIC-active 5-minute cells; no interpolation",
        "coordinate_tolerance_degrees": coordinate_tolerance,
        "maximum_coordinate_mismatch_degrees": {"lat": lat_error, "lon": lon_error},
        "active_cell_count_2d": int(np.count_nonzero(active[0])),
        "layer_semantics": {
            "layer_0": "depth-comparable: both represent 0-0.3 m",
            "layer_1": "depth-comparable: both represent 0.3-1.0 m",
            "layer_2": (
                "not depth-comparable: FAO/WISE copies layer-1 hydraulic properties "
                "and derives variable thickness from 100 mm storage; SoilGrids represents 1-2 m"
            ),
            "fao_wise_layer_thickness_m": fao_depth_summary,
            "soilgrids_layer_bounds_m": [[0.0, 0.3], [0.3, 1.0], [1.0, 2.0]],
        },
        "variables": variables,
        "Wcr_FRACT_semantic_control": wcr,
    }
