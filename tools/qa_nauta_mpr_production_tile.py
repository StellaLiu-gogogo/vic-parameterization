#!/usr/bin/env python3
"""Fail-closed structural and physical QA for a canonical MPR production tile."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import xarray as xr


THREE_D = (
    "porosity", "expt", "Ksat", "theta_fc", "bubble", "quartz",
    "bulk_density", "soil_density", "Wcr_FRACT", "Wpwp_FRACT",
    "Wfc_FRACT", "resid_moist", "soil_depth", "max_moist", "init_moist",
)
TWO_D = ("infilt", "Ds", "Dsmax", "Ws", "c", "elev")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("tile", type=Path)
    parser.add_argument("--expected-active-cells", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with xr.open_dataset(args.tile, engine="netcdf4") as source:
        tile = source.load()
    errors: list[str] = []
    required = set(THREE_D) | set(TWO_D) | {"active_mask"}
    if missing := sorted(required - set(tile.data_vars)):
        errors.append(f"missing variables: {missing}")
    if tuple(tile.sizes.get(name) for name in ("nlayer", "lat", "lon"))[:1] != (3,):
        errors.append("nlayer must have length 3")
    if errors:
        active = np.zeros((tile.sizes.get("lat", 0), tile.sizes.get("lon", 0)), dtype=bool)
    else:
        active = np.asarray(tile["active_mask"].values, dtype=bool)
        if int(active.sum()) != args.expected_active_cells:
            errors.append(
                f"active count {int(active.sum())} != expected {args.expected_active_cells}"
            )
        for name in THREE_D:
            values = np.asarray(tile[name].values, dtype=np.float64)
            active3 = np.broadcast_to(active, values.shape)
            if np.any(~np.isfinite(values[active3])):
                errors.append(f"{name} has missing active values")
            if np.any(np.isfinite(values[~active3])):
                errors.append(f"{name} has finite inactive values")
        for name in TWO_D:
            values = np.asarray(tile[name].values, dtype=np.float64)
            if np.any(~np.isfinite(values[active])):
                errors.append(f"{name} has missing active values")
            if np.any(np.isfinite(values[~active])):
                errors.append(f"{name} has finite inactive values")

    if np.any(active) and not errors:
        p = np.asarray(tile["porosity"].values)
        wp = np.asarray(tile["Wpwp_FRACT"].values) * p
        cr = np.asarray(tile["Wcr_FRACT"].values) * p
        fc = np.asarray(tile["Wfc_FRACT"].values) * p
        active3 = np.broadcast_to(active, p.shape)
        checks = {
            "porosity outside (0,1)": (p <= 0) | (p >= 1),
            "nonpositive Ksat": np.asarray(tile["Ksat"].values) <= 0,
            "nonpositive depth": np.asarray(tile["soil_depth"].values) <= 0,
            "bulk density not below soil density": np.asarray(tile["bulk_density"].values)
            >= np.asarray(tile["soil_density"].values),
            "moisture ordering violation": (np.asarray(tile["resid_moist"].values) > wp)
            | (wp > cr) | (cr > fc) | (fc > p),
            "init_moist exceeds max_moist": np.asarray(tile["init_moist"].values)
            > np.asarray(tile["max_moist"].values),
            "max_moist storage closure violation": ~np.isclose(
                np.asarray(tile["max_moist"].values),
                p * np.asarray(tile["soil_depth"].values) * 1000.0,
                atol=1e-9,
                rtol=0,
            ),
            "init_moist field-capacity closure violation": ~np.isclose(
                np.asarray(tile["init_moist"].values),
                np.asarray(tile["Wfc_FRACT"].values)
                * np.asarray(tile["max_moist"].values),
                atol=1e-9,
                rtol=0,
            ),
        }
        for message, failed in checks.items():
            if np.any(failed & active3):
                errors.append(message)
        for name in ("Ds", "Dsmax"):
            values = np.asarray(tile[name].values)
            if np.any(((values < 0.0001 - 1.0e-12) | (values > 1.0 + 1.0e-12)) & active):
                errors.append(f"{name} outside [0.0001,1]")
        infilt = np.asarray(tile["infilt"].values)
        if np.any(((infilt < 0.01) | (infilt > 0.5)) & active):
            errors.append("infilt outside [0.01,0.5]")
        if not np.allclose(tile["Ds"].values[active], tile["Dsmax"].values[active], atol=2e-12):
            errors.append("D1 and D2 differ despite the frozen historical formulas")
        bottom_max = np.asarray(tile["max_moist"].values)[2]
        ws = np.asarray(tile["Ws"].values)
        if np.any(((ws <= 0) | (ws >= bottom_max)) & active):
            errors.append("Nijssen D3 is outside bottom-layer storage")

    payload = {
        "schema_version": 1,
        "tile": str(args.tile.resolve()),
        "expected_active_cell_count": args.expected_active_cells,
        "active_cell_count": int(active.sum()),
        "ok": not errors,
        "errors": errors,
    }
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite {args.output}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".partial")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(args.output)
    if errors:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
