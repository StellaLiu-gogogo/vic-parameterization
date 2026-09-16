#!/usr/bin/env python3
"""Compare a reproduced tile with Nauta's archived stage outputs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from netCDF4 import Dataset
import numpy as np
import xarray as xr
import yaml


def _coordinate_indices(source: Dataset, y_name: str, x_name: str, tile: xr.Dataset):
    source_y = np.asarray(source.variables[y_name][:], dtype=np.float64)
    source_x = np.asarray(source.variables[x_name][:], dtype=np.float64)
    iy = np.asarray([np.argmin(np.abs(source_y - value)) for value in tile.lat.values])
    ix = np.asarray([np.argmin(np.abs(source_x - value)) for value in tile.lon.values])
    if np.max(np.abs(source_y[iy] - tile.lat.values)) > 1.0e-8 or np.max(
        np.abs(source_x[ix] - tile.lon.values)
    ) > 1.0e-8:
        raise ValueError("Reference and reproduced tile coordinates do not match")
    if not np.all(np.diff(iy) == 1) or not np.all(np.diff(ix) == 1):
        raise ValueError("Reference tile indices are not contiguous")
    return iy, ix


def _read_reference(
    path: Path, variable: str, tile: xr.Dataset, *, y_name: str = "lat_out", x_name: str = "lon_out"
) -> np.ndarray:
    with Dataset(path) as source:
        iy, ix = _coordinate_indices(source, y_name, x_name, tile)
        field = source.variables[variable]
        values = field[..., int(iy[0]) : int(iy[-1]) + 1, int(ix[0]) : int(ix[-1]) + 1]
        return np.ma.filled(values, np.nan).astype(np.float64)


def _metrics(actual: np.ndarray, expected: np.ndarray) -> dict[str, float | int]:
    actual = np.asarray(actual, dtype=np.float64)
    expected = np.asarray(expected, dtype=np.float64)
    finite = np.isfinite(actual) & np.isfinite(expected)
    difference = np.abs(actual - expected)
    return {
        "finite_pair_count": int(finite.sum()),
        "missing_mismatch_count": int(np.count_nonzero(np.isfinite(actual) != np.isfinite(expected))),
        "maximum_absolute_difference": float(np.max(difference[finite])) if np.any(finite) else float("nan"),
        "mean_absolute_difference": float(np.mean(difference[finite])) if np.any(finite) else float("nan"),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("tile", type=Path)
    parser.add_argument("--config", type=Path, default=Path("configs/soil/nauta_mpr_reproduced_v1.yaml"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    references = {name: Path(path) for name, path in config["references"].items()}
    with xr.open_dataset(args.tile, engine="netcdf4") as source:
        tile = source.load()

    checks: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    stage1_map = {
        "porosity": "theta_s_out",
        "expt": "expt",
        "Ksat": "Ksat_out",
        "elev": "elev",
        "bubble": "bubble",
        "quartz": "quartz",
        "bulk_density": "bulk_density",
        "soil_density": "soil_density",
        "theta_fc": "theta_fc_out",
        "Wpwp_FRACT": "Wpwp_FRACT",
        "Wcr_FRACT": "Wcr_FRACT",
        "resid_moist": "resid_moist",
    }
    for output_name, reference_name in stage1_map.items():
        checks[output_name] = (
            tile[output_name].values,
            _read_reference(references["stage1"], reference_name, tile),
        )
    depth2 = _read_reference(references["stage1"], "depth_sl2", tile)
    depth3 = _read_reference(references["stage1"], "depth_sl3", tile)[0]
    checks["soil_depth"] = (
        tile["soil_depth"].values,
        np.stack((np.full_like(depth2, 0.3), depth2, depth3)),
    )
    checks["Ws"] = (
        tile["Ws"].values,
        _read_reference(references["stage1"], "D3", tile)[0],
    )
    checks["Ds"] = (tile["Ds"].values, _read_reference(references["stage2"], "D1", tile))
    checks["Dsmax"] = (
        tile["Dsmax"].values,
        _read_reference(references["stage2"], "D2", tile),
    )
    checks["infilt"] = (
        tile["infilt"].values,
        _read_reference(references["infilt"], "infilt_nijssen", tile),
    )
    metrics = {name: _metrics(actual, expected) for name, (actual, expected) in checks.items()}

    strict_stage1 = set(stage1_map) - {"elev"}
    strict_stage1.update(("soil_depth", "Ws"))
    stage1_ok = all(
        metrics[name]["missing_mismatch_count"] == 0
        and metrics[name]["maximum_absolute_difference"] <= 2.0e-8
        for name in strict_stage1
    )
    # The standalone infilt product was generated after the DEM file changed.
    # Finite common cells must still reproduce numerically; an all-missing
    # ocean/date-line tile is recorded as no-support rather than a failed
    # transfer-function regression.
    infilt_pairs = metrics["infilt"]["finite_pair_count"]
    infilt_ok = (
        (infilt_pairs == 0 and metrics["infilt"]["missing_mismatch_count"] == 0)
        or (
            infilt_pairs > 0
            and metrics["infilt"]["maximum_absolute_difference"] <= 2.0e-8
        )
    )
    d1_d2_identity = _metrics(tile["Ds"].values, tile["Dsmax"].values)
    payload = {
        "schema_version": 1,
        "product_id": config["product_id"],
        "tile": str(args.tile.resolve()),
        "method_regression_ok": bool(stage1_ok and infilt_ok and d1_d2_identity["maximum_absolute_difference"] <= 2.0e-12),
        "stage1_soil_transfer_regression_ok": bool(stage1_ok),
        "infilt_regression_ok": bool(infilt_ok),
        "infilt_reference_support": "no_finite_support" if infilt_pairs == 0 else "finite_overlap",
        "fresh_chain_D1_equals_D2": d1_d2_identity,
        "comparisons": metrics,
        "documented_reference_drift": {
            "elev": "Archived stage1 predates the current DEM file modification; report but do not gate the soil transfer regression.",
            "infilt_mask": "The standalone infilt product and current DEM may differ at a small number of coast/ocean missing cells; finite common cells gate the equation regression.",
        },
    }
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite {args.output}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".partial")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(args.output)
    if not payload["method_regression_ok"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
