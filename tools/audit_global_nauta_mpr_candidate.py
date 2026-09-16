#!/usr/bin/env python3
"""Fail-closed QA for the complete reproduced Nauta MPR VIC candidate."""

from __future__ import annotations

from argparse import ArgumentParser
import json
from pathlib import Path

from netCDF4 import Dataset
import numpy as np

from vic_parameter.soil.mpr_global_assembly import REPLACED_VIC_VARIABLES


SOIL_3D = (
    "expt", "Ksat", "phi_s", "bubble", "quartz", "bulk_density",
    "soil_density", "depth", "init_moist", "max_moist", "Wcr_FRACT",
    "Wpwp_FRACT", "Wfc_FRACT", "resid_moist",
)
SOIL_2D = ("infilt", "Ds", "Dsmax", "Ws", "c", "elev")


def valid(values: np.ndarray, variable) -> np.ndarray:
    result = np.isfinite(values)
    fill = getattr(variable, "_FillValue", np.nan)
    if np.isfinite(fill):
        result &= values != fill
    return result


def equal(left: np.ndarray, right: np.ndarray) -> bool:
    return bool(np.array_equal(left, right, equal_nan=True))


def main() -> None:
    parser = ArgumentParser()
    parser.add_argument("candidate", type=Path)
    parser.add_argument("template", type=Path)
    parser.add_argument("domain", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--lat-chunk", type=int, default=120)
    parser.add_argument(
        "--expected-product-id",
        default="nauta_mpr_reproduced_5m_candidate_v1",
    )
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite {args.output}")

    report = {
        "schema_version": 1,
        "candidate": str(args.candidate.resolve()),
        "template": str(args.template.resolve()),
        "domain": str(args.domain.resolve()),
        "active_cell_count": 0,
        "variables": {},
        "violations": {},
        "non_route_template_differences": [],
        "maximum_init_moist_closure_error_mm": 0.0,
        "maximum_density_vs_storage_porosity_difference": 0.0,
    }
    violations = report["violations"]
    with Dataset(args.candidate) as candidate, Dataset(args.template) as template, Dataset(args.domain) as domain:
        candidate.set_auto_mask(False)
        template.set_auto_mask(False)
        domain.set_auto_mask(False)
        mask = np.asarray(domain.variables["mask"][:] > 0)
        report["active_cell_count"] = int(mask.sum())
        missing = sorted((set(SOIL_3D) | set(SOIL_2D) | {"run_cell"}) - set(candidate.variables))
        report["missing_schema_variables"] = missing
        if missing:
            violations["missing_schema_variables"] = len(missing)
        else:
            run_cell = np.asarray(candidate.variables["run_cell"][:] > 0)
            violations["run_cell_domain_mismatch"] = int(np.count_nonzero(run_cell != mask))

        accumulators = {
            name: {
                "active_missing_count": 0,
                "inactive_nonfill_count": 0,
                "minimum": np.inf,
                "maximum": -np.inf,
            }
            for name in SOIL_3D + SOIL_2D
        }
        if not missing:
            for start in range(0, mask.shape[0], args.lat_chunk):
                stop = min(start + args.lat_chunk, mask.shape[0])
                active2 = mask[start:stop]
                arrays = {}
                for name in SOIL_3D + SOIL_2D:
                    variable = candidate.variables[name]
                    values = np.asarray(
                        variable[:, start:stop, :] if variable.ndim == 3 else variable[start:stop, :],
                        dtype=np.float64,
                    )
                    active = np.broadcast_to(active2, values.shape) if values.ndim == 3 else active2
                    is_valid = valid(values, variable)
                    accumulators[name]["active_missing_count"] += int(np.count_nonzero(active & ~is_valid))
                    accumulators[name]["inactive_nonfill_count"] += int(np.count_nonzero(~active & is_valid))
                    selected = values[active & is_valid]
                    if selected.size:
                        accumulators[name]["minimum"] = min(
                            accumulators[name]["minimum"], float(selected.min())
                        )
                        accumulators[name]["maximum"] = max(
                            accumulators[name]["maximum"], float(selected.max())
                        )
                    arrays[name] = values

                active3 = np.broadcast_to(active2, arrays["depth"].shape)
                density_porosity = 1.0 - arrays["bulk_density"] / arrays["soil_density"]
                # Nauta aggregates porosity, bulk density, and particle density
                # independently. Their post-aggregation ratio therefore is not
                # an identity. The porosity actually used by VIC storage is
                # recoverable exactly from max_moist and layer thickness.
                storage_porosity = arrays["max_moist"] / (arrays["depth"] * 1000.0)
                violations["density_order"] = violations.get("density_order", 0) + int(np.count_nonzero(
                    active3 & ((arrays["bulk_density"] <= 0) | (arrays["soil_density"] <= arrays["bulk_density"]))
                ))
                violations["density_porosity_bounds"] = violations.get("density_porosity_bounds", 0) + int(np.count_nonzero(
                    active3 & ((density_porosity <= 0) | (density_porosity >= 1))
                ))
                violations["storage_porosity_bounds"] = violations.get("storage_porosity_bounds", 0) + int(np.count_nonzero(
                    active3 & ((storage_porosity <= 0) | (storage_porosity >= 1))
                ))
                violations["depth_nonpositive"] = violations.get("depth_nonpositive", 0) + int(np.count_nonzero(
                    active3 & (arrays["depth"] <= 0)
                ))
                violations["top_layer_thicker_than_second"] = violations.get(
                    "top_layer_thicker_than_second", 0
                ) + int(np.count_nonzero(active2 & (arrays["depth"][0] > arrays["depth"][1])))
                violations["moisture_fraction_order"] = violations.get("moisture_fraction_order", 0) + int(np.count_nonzero(
                    active3 & ((arrays["resid_moist"] > arrays["Wpwp_FRACT"] * storage_porosity)
                               | (arrays["Wpwp_FRACT"] > arrays["Wcr_FRACT"])
                               | (arrays["Wcr_FRACT"] > arrays["Wfc_FRACT"])
                               | (arrays["Wfc_FRACT"] > 1)
                               | (arrays["Wpwp_FRACT"] < 0))
                ))
                porosity_difference = np.abs(density_porosity - storage_porosity)
                report["maximum_density_vs_storage_porosity_difference"] = max(
                    report["maximum_density_vs_storage_porosity_difference"],
                    float(np.nanmax(porosity_difference[active3])),
                )
                violations["max_moist_nonpositive"] = violations.get(
                    "max_moist_nonpositive", 0
                ) + int(np.count_nonzero(active3 & (arrays["max_moist"] <= 0)))
                expected_init = arrays["Wfc_FRACT"] * arrays["max_moist"]
                init_error = np.abs(arrays["init_moist"] - expected_init)
                report["maximum_init_moist_closure_error_mm"] = max(
                    report["maximum_init_moist_closure_error_mm"],
                    float(np.nanmax(init_error[active3])),
                )
                violations["init_moist_closure_gt_1e-8_mm"] = violations.get(
                    "init_moist_closure_gt_1e-8_mm", 0
                ) + int(np.count_nonzero(active3 & (init_error > 1e-8)))
                violations["phi_s_not_zero"] = violations.get("phi_s_not_zero", 0) + int(
                    np.count_nonzero(active3 & (arrays["phi_s"] != 0))
                )
                violations["Ksat_nonpositive"] = violations.get("Ksat_nonpositive", 0) + int(
                    np.count_nonzero(active3 & (arrays["Ksat"] <= 0))
                )
                violations["infilt_bounds"] = violations.get("infilt_bounds", 0) + int(
                    np.count_nonzero(active2 & ((arrays["infilt"] < 0.01) | (arrays["infilt"] > 0.5)))
                )
                violations["Ds_bounds"] = violations.get("Ds_bounds", 0) + int(
                    np.count_nonzero(active2 & ((arrays["Ds"] < 0.0001 - 1e-12) | (arrays["Ds"] > 1)))
                )
                violations["Dsmax_bounds"] = violations.get("Dsmax_bounds", 0) + int(
                    np.count_nonzero(active2 & ((arrays["Dsmax"] < 0.0001 - 1e-12) | (arrays["Dsmax"] > 1)))
                )
                violations["D1_D2_identity"] = violations.get("D1_D2_identity", 0) + int(
                    np.count_nonzero(active2 & ~np.isclose(arrays["Ds"], arrays["Dsmax"], atol=2e-12, rtol=0))
                )
                violations["c_not_two"] = violations.get("c_not_two", 0) + int(
                    np.count_nonzero(active2 & (arrays["c"] != 2.0))
                )

        for name, values in accumulators.items():
            values["minimum"] = None if not np.isfinite(values["minimum"]) else values["minimum"]
            values["maximum"] = None if not np.isfinite(values["maximum"]) else values["maximum"]
            report["variables"][name] = values

        changed = []
        excluded = set(REPLACED_VIC_VARIABLES)
        for name in template.variables:
            if name in excluded:
                continue
            if name not in candidate.variables:
                changed.append(name)
                continue
            left = candidate.variables[name]
            right = template.variables[name]
            if left.dimensions != right.dimensions or left.shape != right.shape:
                changed.append(name)
                continue
            if "lat" not in left.dimensions:
                same = equal(np.asarray(left[:]), np.asarray(right[:]))
            else:
                axis = left.dimensions.index("lat")
                same = True
                for start in range(0, mask.shape[0], args.lat_chunk):
                    index = [slice(None)] * left.ndim
                    index[axis] = slice(start, min(start + args.lat_chunk, mask.shape[0]))
                    if not equal(np.asarray(left[tuple(index)]), np.asarray(right[tuple(index)])):
                        same = False
                        break
            if not same:
                changed.append(name)
        report["non_route_template_differences"] = changed
        expected_attrs = {
            "product_id": args.expected_product_id,
            "product_stage": "complete_vic_parameter_candidate",
            "vic_baseflow_option": "NIJSSEN2001",
            "not_authorized_for_global_production": "true",
        }
        report["attribute_mismatches"] = {
            name: {"expected": expected, "actual": getattr(candidate, name, None)}
            for name, expected in expected_attrs.items()
            if getattr(candidate, name, None) != expected
        }

    hard_failures = (
        report["active_cell_count"] != 2_188_551
        or bool(report["missing_schema_variables"])
        or any(violations.values())
        or bool(report["non_route_template_differences"])
        or bool(report["attribute_mismatches"])
        or any(values["active_missing_count"] for values in report["variables"].values())
        or any(values["inactive_nonfill_count"] for values in report["variables"].values())
    )
    report["ok"] = not hard_failures
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".partial")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(args.output)
    if hard_failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
