#!/usr/bin/env python3
"""Fail-closed global QA for the assembled VIC image-driver soil candidate."""

from argparse import ArgumentParser
import json
from pathlib import Path

from netCDF4 import Dataset
import numpy as np


SOIL_3D = (
    "expt", "Ksat", "phi_s", "bubble", "quartz", "bulk_density",
    "soil_density", "depth", "init_moist", "max_moist",
    "Wcr_FRACT", "Wpwp_FRACT", "Wfc_FRACT", "resid_moist",
)
SOIL_2D = ("Ds", "Dsmax", "Ws", "c")
PROVENANCE = {
    "soil_parameter_source_flag", "soil_profile_source_flag",
    "residual_moisture_source_flag", "phi_s_compatibility_flag",
    "gapfill_distance_degrees", "Ksat_valid_fraction",
    "Wcr_FRACT_valid_fraction", "Wpwp_FRACT_valid_fraction",
    "Wfc_FRACT_valid_fraction", "bubble_valid_fraction",
    "bulk_density_valid_fraction", "expt_valid_fraction",
    "phi_s_valid_fraction", "porosity_valid_fraction",
    "quartz_valid_fraction", "resid_moist_valid_fraction",
    "soil_depth_source_class", "soil_depth_nearest_distance_km",
    "baseflow_source_distance_km",
}


def main() -> None:
    parser = ArgumentParser()
    parser.add_argument("candidate", type=Path)
    parser.add_argument("template", type=Path)
    parser.add_argument("domain", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--lat-chunk", type=int, default=120)
    parser.add_argument("--expected-isolated-bulk-density-gapfill-count", type=int)
    parser.add_argument("--expected-moisture-invalid-default-count", type=int)
    parser.add_argument("--expected-phi-compatibility-count", type=int)
    parser.add_argument("--expected-wilting-repair-count", type=int)
    parser.add_argument("--expected-critical-repair-count", type=int)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)

    report = {
        "schema_version": 1,
        "candidate": str(args.candidate.resolve()),
        "template": str(args.template.resolve()),
        "domain": str(args.domain.resolve()),
        "variables": {},
        "violations": {},
        "non_soil_template_difference_count": 0,
        "maximum_closure_error_mm": {"max_moist": 0.0, "init_moist": 0.0},
    }
    violations = report["violations"]
    with Dataset(args.candidate) as candidate, Dataset(args.template) as template, Dataset(args.domain) as domain:
        candidate.set_auto_mask(False)
        template.set_auto_mask(False)
        domain.set_auto_mask(False)
        mask = np.asarray(domain.variables["mask"][:] > 0)
        report["active_cell_count"] = int(mask.sum())
        run_cell = np.asarray(candidate.variables["run_cell"][:] > 0)
        violations["run_cell_domain_mismatch"] = int(np.count_nonzero(run_cell != mask))
        missing_schema = sorted((set(SOIL_3D) | set(SOIL_2D) | PROVENANCE) - set(candidate.variables))
        report["missing_schema_variables"] = missing_schema

        accumulators = {
            name: {"active_missing_count": 0, "inactive_nonfill_count": 0, "minimum": np.inf, "maximum": -np.inf}
            for name in SOIL_3D + SOIL_2D
        }
        for start in range(0, mask.shape[0], args.lat_chunk):
            stop = min(start + args.lat_chunk, mask.shape[0])
            active2 = mask[start:stop]
            arrays = {}
            for name in SOIL_3D + SOIL_2D:
                variable = candidate.variables[name]
                values = np.asarray(variable[:, start:stop, :] if values_ndim(variable) == 3 else variable[start:stop, :])
                active = np.broadcast_to(active2, values.shape) if values.ndim == 3 else active2
                fill = getattr(variable, "_FillValue", np.nan)
                valid = np.isfinite(values) & (values != fill)
                accumulators[name]["active_missing_count"] += int(np.count_nonzero(active & ~valid))
                accumulators[name]["inactive_nonfill_count"] += int(np.count_nonzero(~active & valid))
                selected = values[active & valid]
                if selected.size:
                    accumulators[name]["minimum"] = min(accumulators[name]["minimum"], float(selected.min()))
                    accumulators[name]["maximum"] = max(accumulators[name]["maximum"], float(selected.max()))
                arrays[name] = values

            active3 = np.broadcast_to(active2, arrays["depth"].shape)
            porosity = 1.0 - arrays["bulk_density"] / arrays["soil_density"]
            violations["density_order"] = violations.get("density_order", 0) + int(np.count_nonzero(
                active3 & ((arrays["bulk_density"] <= 0) | (arrays["soil_density"] <= arrays["bulk_density"]))
            ))
            violations["depth_minimum"] = violations.get("depth_minimum", 0) + int(np.count_nonzero(
                active3 & (arrays["depth"] < 0.001)
            ))
            violations["top_layer_thicker_than_second"] = violations.get("top_layer_thicker_than_second", 0) + int(np.count_nonzero(
                active2 & (arrays["depth"][0] > arrays["depth"][1])
            ))
            violations["moisture_fraction_order"] = violations.get("moisture_fraction_order", 0) + int(np.count_nonzero(
                active3 & ((arrays["Wpwp_FRACT"] >= arrays["Wcr_FRACT"]) |
                           (arrays["Wcr_FRACT"] > arrays["Wfc_FRACT"]) |
                           (arrays["Wfc_FRACT"] > 1) | (arrays["Wpwp_FRACT"] < 0))
            ))
            violations["wilting_below_residual"] = violations.get("wilting_below_residual", 0) + int(np.count_nonzero(
                active3 & (arrays["Wpwp_FRACT"] * porosity <= arrays["resid_moist"])
            ))
            expected_max = porosity * arrays["depth"] * 1000.0
            max_error = np.abs(arrays["max_moist"] - expected_max)
            report["maximum_closure_error_mm"]["max_moist"] = max(
                report["maximum_closure_error_mm"]["max_moist"], float(np.nanmax(max_error[active3]))
            )
            violations["max_moist_closure_gt_1e-3_mm"] = violations.get("max_moist_closure_gt_1e-3_mm", 0) + int(np.count_nonzero(
                active3 & (max_error > 1e-3)
            ))
            expected_init = arrays["Wcr_FRACT"] * arrays["max_moist"]
            init_error = np.abs(arrays["init_moist"] - expected_init)
            report["maximum_closure_error_mm"]["init_moist"] = max(
                report["maximum_closure_error_mm"]["init_moist"], float(np.nanmax(init_error[active3]))
            )
            violations["init_moist_closure_gt_1e-3_mm"] = violations.get("init_moist_closure_gt_1e-3_mm", 0) + int(np.count_nonzero(
                active3 & (init_error > 1e-3)
            ))

            phi_flag = np.asarray(candidate.variables["phi_s_compatibility_flag"][:, start:stop, :])
            phi = arrays["phi_s"]
            violations["phi_s_compatibility_semantics"] = violations.get("phi_s_compatibility_semantics", 0) + int(np.count_nonzero(
                active3 & (((phi_flag == 1) & (phi <= 0)) | ((phi_flag == 2) & (phi != 0)) |
                           ~np.isin(phi_flag, (1, 2)))
            ))

        for name, values in accumulators.items():
            values["minimum"] = None if not np.isfinite(values["minimum"]) else values["minimum"]
            values["maximum"] = None if not np.isfinite(values["maximum"]) else values["maximum"]
            report["variables"][name] = values

        excluded = set(SOIL_3D) | set(SOIL_2D) | PROVENANCE | {"run_cell"}
        changed = []
        for name in template.variables:
            if name in excluded:
                continue
            left = candidate.variables[name]
            right = template.variables[name]
            if left.dimensions != right.dimensions or left.shape != right.shape:
                changed.append(name)
                continue
            if "lat" not in left.dimensions:
                equal = np.array_equal(np.asarray(left[:]), np.asarray(right[:]), equal_nan=True)
            else:
                axis = left.dimensions.index("lat")
                equal = True
                for start in range(0, mask.shape[0], args.lat_chunk):
                    slices = [slice(None)] * left.ndim
                    slices[axis] = slice(start, min(start + args.lat_chunk, mask.shape[0]))
                    index = tuple(slices)
                    if not np.array_equal(np.asarray(left[index]), np.asarray(right[index]), equal_nan=True):
                        equal = False
                        break
            if not equal:
                changed.append(name)
        report["non_soil_template_difference_count"] = len(changed)
        report["non_soil_template_differences"] = changed
        report["isolated_bulk_density_gapfill_count"] = int(getattr(candidate, "isolated_bulk_density_gapfill_count"))
        report["vic_moisture_invalid_default_count"] = int(getattr(candidate, "vic_moisture_invalid_default_count"))
        report["phi_s_historical_unused_zero_count"] = int(getattr(candidate, "phi_s_historical_unused_zero_count"))
        report["vic_wilting_raised_above_residual_count"] = int(
            getattr(candidate, "vic_wilting_raised_above_residual_count")
        )
        report["vic_critical_moisture_raised_above_wilting_count"] = int(
            getattr(candidate, "vic_critical_moisture_raised_above_wilting_count")
        )
        phi_flag = np.asarray(candidate.variables["phi_s_compatibility_flag"][:])
        report["phi_s_compatibility_flag_2_count"] = int(np.count_nonzero(phi_flag == 2))
        report["compression"] = {
            name: candidate.variables[name].filters() for name in SOIL_3D + SOIL_2D
        }

    expected_counts = {
        "isolated_bulk_density_gapfill_count": args.expected_isolated_bulk_density_gapfill_count,
        "vic_moisture_invalid_default_count": args.expected_moisture_invalid_default_count,
        "phi_s_historical_unused_zero_count": args.expected_phi_compatibility_count,
        "vic_wilting_raised_above_residual_count": args.expected_wilting_repair_count,
        "vic_critical_moisture_raised_above_wilting_count": args.expected_critical_repair_count,
    }
    report["expected_counts"] = expected_counts
    report["expected_count_mismatches"] = {
        name: {"expected": expected, "actual": report[name]}
        for name, expected in expected_counts.items()
        if expected is not None and report[name] != expected
    }

    hard_failures = (
        bool(report["missing_schema_variables"])
        or report["active_cell_count"] != 2188551
        or report["non_soil_template_difference_count"] != 0
        or bool(report["expected_count_mismatches"])
        or report["phi_s_compatibility_flag_2_count"]
        != report["phi_s_historical_unused_zero_count"]
        or any(violations.values())
        or any(values["active_missing_count"] for values in report["variables"].values())
        or any(values["inactive_nonfill_count"] for values in report["variables"].values())
    )
    report["ok"] = not hard_failures
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".partial")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    temporary.replace(args.output)
    if hard_failures:
        raise SystemExit(1)


def values_ndim(variable) -> int:
    return len(variable.dimensions)


if __name__ == "__main__":
    main()
