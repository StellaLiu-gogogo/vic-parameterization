#!/usr/bin/env python3
"""Create a VIC-compatible candidate by snapping layer-2 roundoff at 0.3 m."""

from __future__ import annotations

from argparse import ArgumentParser
import json
from pathlib import Path
import shutil

from netCDF4 import Dataset
import numpy as np

from vic_parameter.soil.mpr_reproduction import snap_roundoff_below_lower_bound


def main() -> None:
    parser = ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("domain", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--expected-count", type=int, required=True)
    parser.add_argument("--lat-chunk", type=int, default=120)
    args = parser.parse_args()
    for path in (args.output, args.report):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite {path}")
    temporary = args.output.with_suffix(args.output.suffix + ".partial")
    if temporary.exists():
        raise FileExistsError(f"Stale atomic output exists: {temporary}")

    with Dataset(args.domain) as domain:
        mask = np.asarray(domain.variables["mask"][:] > 0)
    count = 0
    maximum_adjustment = 0.0
    shutil.copy2(args.source, temporary)
    try:
        with Dataset(temporary, "r+") as output:
            output.set_auto_mask(False)
            depth = output.variables["depth"]
            max_moist = output.variables["max_moist"]
            init_moist = output.variables["init_moist"]
            wfc = output.variables["Wfc_FRACT"]
            for start in range(0, mask.shape[0], args.lat_chunk):
                stop = min(start + args.lat_chunk, mask.shape[0])
                active = mask[start:stop]
                top = np.asarray(depth[0, start:stop, :], dtype=np.float64)
                second = np.asarray(depth[1, start:stop, :], dtype=np.float64)
                candidate = np.where(active, second - top + 0.3, np.nan)
                snapped, current_count = snap_roundoff_below_lower_bound(candidate, 0.3)
                affected = active & (snapped != candidate)
                count += current_count
                if np.any(affected):
                    new_second = second.copy()
                    new_second[affected] = top[affected]
                    maximum_adjustment = max(
                        maximum_adjustment,
                        float(np.max(new_second[affected] - second[affected])),
                    )
                    old_max = np.asarray(max_moist[1, start:stop, :], dtype=np.float64)
                    storage_porosity = old_max / (second * 1000.0)
                    new_max = old_max.copy()
                    new_max[affected] = storage_porosity[affected] * new_second[affected] * 1000.0
                    new_init = np.asarray(init_moist[1, start:stop, :], dtype=np.float64)
                    wfc_values = np.asarray(wfc[1, start:stop, :], dtype=np.float64)
                    new_init[affected] = wfc_values[affected] * new_max[affected]
                    depth[1, start:stop, :] = new_second
                    max_moist[1, start:stop, :] = new_max
                    init_moist[1, start:stop, :] = new_init
            if count != args.expected_count:
                raise ValueError(f"Roundoff snap count {count} != expected {args.expected_count}")
            output.setncattr("product_id", "nauta_mpr_reproduced_5m_candidate_v2")
            output.setncattr("source_candidate", str(args.source.resolve()))
            output.setncattr("vic_depth_roundoff_snap_count", count)
            output.setncattr("vic_depth_roundoff_snap_tolerance_m", 1.0e-12)
            output.setncattr(
                "vic_depth_roundoff_snap_reason",
                "Prevent strict VIC layer0>layer1 check from treating <=1e-12 m MPR roundoff as a physical reversal",
            )
        temporary.replace(args.output)
    except Exception:
        if temporary.exists():
            temporary.unlink()
        raise

    payload = {
        "schema_version": 1,
        "source": str(args.source.resolve()),
        "output": str(args.output.resolve()),
        "product_id": "nauta_mpr_reproduced_5m_candidate_v2",
        "roundoff_snap_count": count,
        "tolerance_m": 1.0e-12,
        "maximum_adjustment_m": maximum_adjustment,
        "status": "patched_candidate_pending_global_audit",
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    report_temporary = args.report.with_suffix(args.report.suffix + ".partial")
    report_temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    report_temporary.replace(args.report)


if __name__ == "__main__":
    main()
