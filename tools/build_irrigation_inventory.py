#!/usr/bin/env python3
"""Build a machine-readable irrigation-parameter inventory.

This script is intentionally conservative:
- it records path-level provenance and netCDF metadata when files exist;
- it does not mutate any input products;
- it can be rerun incrementally as more legacy files are discovered.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import netCDF4
except ImportError:  # pragma: no cover
    netCDF4 = None


KNOWN_REFERENCES = [
    {
        "role": "current_humanimpact_run_config",
        "path": "/lustre/nobackup/WUR/ESG/liu297/vic_global/02oc_humanimpact/00Test/03config/vic_config.txt",
        "references_irrigation": True,
    },
    {
        "role": "legacy_irrigation_parameter",
        "path": "/lustre/backup/WUR/ESG/marin052/irrigationParameters/output/irrigationParameters.nc",
        "references_irrigation": True,
    },
    {
        "role": "legacy_irrigation_parameter_30min_source",
        "path": "/lustre/backup/WUR/ESG/marin052/irrigationParameters/input/irrigationParameters.nc",
        "references_irrigation": True,
    },
    {
        "role": "legacy_irrigation_parameter_build_script",
        "path": "/lustre/backup/WUR/ESG/marin052/irrigationParameters/scripts/updateIrrigationParameters.sh",
        "references_irrigation": True,
    },
    {
        "role": "legacy_irrigation_groundwater_source_2015_declared_missing",
        "path": "/lustre/backup/WUR/ESG/marin052/bram_waterUseForcing/irrigation/output/gwfrac/irrigationGroundwaterFraction_5min_global_2015.nc",
        "references_irrigation": True,
    },
    {
        "role": "legacy_irrigation_groundwater_source_2015_surviving_candidate",
        "path": "/lustre/backup/WUR/ESG/marin052/waterUseForcing/irrigation/output/gwfrac/irrigationGroundwaterFraction_5min_global_2015.nc",
        "references_irrigation": True,
    },
    {
        "role": "legacy_main_parameters",
        "path": "/lustre/backup/WUR/ESG/marin052/parameters/vic_global_5min_params_nogl_MIRCA_NNfilled_nvegUpdated_rootreset2_dpfixed_Jan2015Cv_v2.nc",
        "references_irrigation": True,
    },
    {
        "role": "legacy_wateruse_parameters",
        "path": "/lustre/backup/WUR/ESG/marin052/waterUseParameters/output/waterUseParameters_future.nc",
        "references_irrigation": False,
    },
    {
        "role": "candidate_irrigation_parameter_v1",
        "path": "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/human_impact/irrigation_parameter_candidate_v1/irrigationParameters_5min_candidate_v1.nc",
        "references_irrigation": True,
    },
    {
        "role": "candidate_irrigation_parameter_v1_qa",
        "path": "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/manifests/human_impact/irrigation_parameter_candidate_v1_qa.json",
        "references_irrigation": True,
    },
    {
        "role": "irrigation_component_status_v1",
        "path": "/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/manifests/human_impact/irrigation_component_status_v1.json",
        "references_irrigation": True,
    },
]


def sha256_file(path: Path) -> str | None:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_vic_config_references(text: str) -> list[str]:
    refs: list[str] = []
    for line in text.splitlines():
        if "IRRIGATION_PARAMETERS" in line or "WATERUSE_PARAMETERS" in line:
            refs.append(line.strip())
    return refs


def parse_vic_config_options(text: str) -> dict[str, str]:
    names = {
        "IRRIGATION",
        "WATERUSE",
        "WOFOST",
        "POTENTIAL_IRRIGATION",
        "EFFICIENT_IRRIGATION",
        "OFFSET_IRRIGATION",
        "PBARE",
    }
    options: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        fields = line.split()
        if len(fields) >= 2 and fields[0] in names:
            options[fields[0]] = fields[1]
    return options


def scalar_values(var: Any, limit: int = 32) -> list[Any] | None:
    if var.size > limit:
        return None
    values = var[:]
    if hasattr(values, "filled"):
        values = values.filled(None)
    return values.tolist()


def build_contract_checks(
    variables: set[str], veg_class: list[Any] | None, paddy: list[Any] | None, malformed_fill: list[str]
) -> dict[str, Any]:
    expected_classes = [14, 15]
    expected_paddy = [0, 1]
    required = {"veg_class", "paddy", "groundwater_fraction", "irrigation_efficiency"}
    checks = {
        "required_variables_present": required.issubset(variables),
        "missing_required_variables": sorted(required - variables),
        "target_veg_class_values": expected_classes,
        "actual_veg_class_values": veg_class,
        "veg_class_matches_16class_contract": veg_class == expected_classes,
        "target_paddy_values": expected_paddy,
        "actual_paddy_values": paddy,
        "paddy_mapping_matches_contract": paddy == expected_paddy,
        "has_irrigation_offset": "irrigation_offset" in variables,
        "malformed_fillvalue_attributes": malformed_fill,
    }
    checks["eligible_as_16class_source"] = all(
        [
            checks["required_variables_present"],
            checks["veg_class_matches_16class_contract"],
            checks["paddy_mapping_matches_contract"],
            not checks["malformed_fillvalue_attributes"],
        ]
    )
    return checks


def irrigation_contract_checks(ds: Any) -> dict[str, Any]:
    variables = set(ds.variables)
    veg_class = scalar_values(ds.variables["veg_class"]) if "veg_class" in variables else None
    paddy = scalar_values(ds.variables["paddy"]) if "paddy" in variables else None
    malformed_fill = [
        name for name, var in ds.variables.items() if "eulaVlliF_" in var.ncattrs()
    ]
    return build_contract_checks(variables, veg_class, paddy, malformed_fill)


def summarize_netcdf_ncks(path: Path) -> dict[str, Any]:
    if shutil.which("ncks") is None:
        return {"error": "neither netCDF4 nor ncks is available"}
    metadata = json.loads(
        subprocess.run(
            ["ncks", "--json", "-m", str(path)],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    )
    variables = metadata.get("variables", {})
    metadata["metadata_backend"] = "ncks --json"
    metadata["global_attributes"] = {}
    class_names = [name for name in ("veg_class", "paddy", "irr_class") if name in variables]
    if {"veg_class", "paddy"}.issubset(class_names):
        class_data = json.loads(
            subprocess.run(
                ["ncks", "--json", "-v", ",".join(class_names), str(path)],
                check=True,
                capture_output=True,
                text=True,
            ).stdout
        )
        data_variables = class_data.get("variables", {})
        metadata["irrigation_contract_checks"] = build_contract_checks(
            set(variables),
            data_variables.get("veg_class", {}).get("data"),
            data_variables.get("paddy", {}).get("data"),
            [name for name, item in variables.items() if "eulaVlliF_" in item.get("attributes", {})],
        )
    return metadata


def summarize_netcdf(path: Path) -> dict[str, Any]:
    if netCDF4 is None:
        try:
            return summarize_netcdf_ncks(path)
        except (subprocess.CalledProcessError, json.JSONDecodeError) as exc:
            return {"error": f"ncks metadata read failed: {exc}"}
    out: dict[str, Any] = {"dimensions": {}, "variables": {}, "global_attributes": {}}
    with netCDF4.Dataset(path) as ds:
        for name, dim in ds.dimensions.items():
            out["dimensions"][name] = {"size": len(dim), "unlimited": dim.isunlimited()}
        for attr in ds.ncattrs():
            out["global_attributes"][attr] = getattr(ds, attr)
        for name, var in ds.variables.items():
            meta: dict[str, Any] = {
                "dimensions": list(var.dimensions),
                "dtype": str(var.dtype),
                "shape": list(var.shape),
                "chunking": "contiguous",
                "filters": {},
                "attributes": {},
            }
            try:
                meta["chunking"] = var.chunking()
            except Exception:
                pass
            try:
                meta["filters"] = var.filters()
            except Exception:
                pass
            for attr in var.ncattrs():
                meta["attributes"][attr] = getattr(var, attr)
            out["variables"][name] = meta
        if {"veg_class", "paddy"}.issubset(ds.variables):
            out["irrigation_contract_checks"] = irrigation_contract_checks(ds)
    return out


def inspect_path(path_str: str, role: str, config_refs: list[str], checksum_limit_bytes: int) -> dict[str, Any]:
    path = Path(path_str)
    entry: dict[str, Any] = {
        "path": path_str,
        "exists": path.exists(),
        "role": role,
        "references_in_current_config": bool(config_refs and any(path_str in r for r in config_refs)),
    }
    if path.exists():
        entry["size_bytes"] = path.stat().st_size
        if entry["size_bytes"] <= checksum_limit_bytes:
            entry["sha256"] = sha256_file(path)
        else:
            entry["sha256"] = None
            entry["checksum_skipped_reason"] = f"file larger than {checksum_limit_bytes} bytes"
        if path.suffix in {".nc", ".nc4"}:
            entry["netcdf"] = summarize_netcdf(path)
    return entry


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    parser.add_argument("--config", default="/lustre/nobackup/WUR/ESG/liu297/vic_global/02oc_humanimpact/00Test/03config/vic_config.txt")
    parser.add_argument("--checksum-limit-bytes", type=int, default=500_000_000)
    args = parser.parse_args()

    config_path = Path(args.config)
    config_text = config_path.read_text(encoding="utf-8", errors="replace") if config_path.exists() else ""
    config_refs = parse_vic_config_references(config_text)
    config_options = parse_vic_config_options(config_text)

    inventory = {
        "schema_version": 1,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "config": str(config_path),
        "config_options": config_options,
        "config_references": config_refs,
        "entries": [
            inspect_path(item["path"], item["role"], config_refs, args.checksum_limit_bytes)
            for item in KNOWN_REFERENCES
        ],
    }

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(inventory, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {output}")


if __name__ == "__main__":
    main()
