"""Build read-only FAO/WISE-Cosby intermediate tiles from the source archive."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import tarfile
from uuid import uuid4

import numpy as np
import xarray as xr

from .historical import append_fixed_storage_layer, fixed_storage_layer_depth_m
from .idrisi import read_ascii_surface_window
from .legacy_texture import lookup_texture_membership
from .usda_texture import classify_usda_membership


ARCHIVE_PREFIX = "vicsoil_global/soilprogram/SURFACES"
SOURCE_ROWS = 1686
SOURCE_COLUMNS = 4320
TARGET_ROWS = 1680
REQUIRED_SURFACES = (
    "Sand30", "Sand100", "Silt30", "Silt100", "Clay30", "Clay100",
    "BulkDens30", "BulkDens100",
)


def extract_required_surfaces(
    archive: str | Path,
    destination: str | Path,
    manifest: str | Path,
) -> dict[str, object]:
    """Copy required compressed members atomically without altering the archive."""
    archive = Path(archive).resolve()
    destination = Path(destination).resolve()
    manifest = Path(manifest).resolve()
    if destination.exists() or manifest.exists():
        raise FileExistsError("Refusing to overwrite extracted surfaces or manifest")
    temporary = destination.with_name(f".{destination.name}.{uuid4().hex}.partial")
    temporary.mkdir(parents=True)
    records = []
    try:
        with tarfile.open(archive, mode="r:gz") as bundle:
            for name in REQUIRED_SURFACES:
                member_name = f"{ARCHIVE_PREFIX}/{name}.srf.gz"
                source = bundle.extractfile(member_name)
                if source is None:
                    raise FileNotFoundError(member_name)
                output = temporary / f"{name}.srf.gz"
                digest = hashlib.sha256()
                with output.open("wb") as target:
                    while chunk := source.read(1024 * 1024):
                        target.write(chunk)
                        digest.update(chunk)
                records.append(
                    {"name": name, "member": member_name, "bytes": output.stat().st_size,
                     "sha256": digest.hexdigest()}
                )
        os.replace(temporary, destination)
        payload = {
            "schema_version": 1,
            "source_archive": str(archive),
            "destination": str(destination),
            "files": records,
        }
        manifest.parent.mkdir(parents=True, exist_ok=True)
        partial_manifest = manifest.with_suffix(manifest.suffix + ".partial")
        partial_manifest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.replace(partial_manifest, manifest)
        return payload
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise


def _read_archive_surface(
    archive: Path,
    member_name: str,
    *,
    output_rows: slice,
    output_columns: slice,
) -> np.ndarray:
    # Output latitude is south-to-north; archived rows are north-to-south.
    start, stop, step = output_rows.indices(TARGET_ROWS)
    if step != 1:
        raise ValueError("Output rows must be a contiguous forward slice")
    source_rows = slice(TARGET_ROWS - stop, TARGET_ROWS - start)
    member = f"{ARCHIVE_PREFIX}/{member_name}.srf.gz"
    with tarfile.open(archive, mode="r:gz") as bundle:
        extracted = bundle.extractfile(member)
        if extracted is None:
            raise FileNotFoundError(f"Archive member not found: {member}")
        with gzip.GzipFile(fileobj=extracted, mode="rb") as compressed:
            lines = (line.decode("ascii") for line in compressed)
            return read_ascii_surface_window(
                lines,
                source_shape=(SOURCE_ROWS, SOURCE_COLUMNS),
                row_slice=source_rows,
                column_slice=output_columns,
                flip_latitude=True,
            )


def _read_local_surface(
    source_directory: Path,
    member_name: str,
    *,
    output_rows: slice,
    output_columns: slice,
) -> np.ndarray:
    start, stop, step = output_rows.indices(TARGET_ROWS)
    if step != 1:
        raise ValueError("Output rows must be a contiguous forward slice")
    source_rows = slice(TARGET_ROWS - stop, TARGET_ROWS - start)
    path = source_directory / f"{member_name}.srf.gz"
    with gzip.open(path, mode="rt", encoding="ascii") as lines:
        return read_ascii_surface_window(
            lines,
            source_shape=(SOURCE_ROWS, SOURCE_COLUMNS),
            row_slice=source_rows,
            column_slice=output_columns,
            flip_latitude=True,
        )


def build_prior_tile(
    archive: str | Path,
    domain: xr.Dataset,
    *,
    output_rows: slice,
    output_columns: slice,
) -> xr.Dataset:
    """Build a three-layer prior tile; this is not a complete VIC parameter file."""
    archive = Path(archive)
    reader = _read_local_surface if archive.is_dir() else _read_archive_surface
    source_names = {
        "sand": ("Sand30", "Sand100"),
        "silt": ("Silt30", "Silt100"),
        "clay": ("Clay30", "Clay100"),
        "bulk_density": ("BulkDens30", "BulkDens100"),
    }
    two_layer = {
        name: np.stack(
            [
                reader(
                    archive,
                    member,
                    output_rows=output_rows,
                    output_columns=output_columns,
                )
                for member in members
            ]
        )
        for name, members in source_names.items()
    }
    for name, values in two_layer.items():
        values[(values == -2) | (values == -1)] = np.nan
        if name == "bulk_density":
            values *= 1000.0

    membership = classify_usda_membership(two_layer["sand"], two_layer["clay"])
    hydraulic = lookup_texture_membership(membership)
    three_layer = {
        name: append_fixed_storage_layer(values, axis=0)
        for name, values in {**two_layer, **hydraulic}.items()
        if name not in {"silt_membership", "hydraulic_class_count"}
    }
    porosity = three_layer["porosity"]
    depth = np.empty_like(porosity)
    depth[0] = 0.30
    depth[1] = 0.70
    depth[2] = fixed_storage_layer_depth_m(porosity[2])
    depth[~np.isfinite(porosity)] = np.nan
    three_layer["depth"] = depth
    three_layer["soil_density"] = three_layer["bulk_density"] / (1.0 - porosity)
    three_layer["quartz"] = three_layer["sand"] / 100.0
    three_layer["bubble"] = 4.3 + 0.32 * three_layer["expt"]
    three_layer["init_moist"] = (
        three_layer["Wcr_FRACT"] * porosity * depth * 1000.0
    )

    tile_domain = domain.isel(lat=output_rows, lon=output_columns)
    coords = {
        "nlayer": np.arange(1, 4, dtype=np.int16),
        "lat": tile_domain["lat"],
        "lon": tile_domain["lon"],
    }
    data_vars = {
        name: (("nlayer", "lat", "lon"), values)
        for name, values in three_layer.items()
    }
    data_vars["silt_membership"] = (
        ("source_layer", "lat", "lon"),
        hydraulic["silt_membership"].astype(np.int8),
    )
    data_vars["hydraulic_class_count"] = (
        ("source_layer", "lat", "lon"),
        hydraulic["hydraulic_class_count"].astype(np.int8),
    )
    data_vars["source_valid"] = (
        ("source_layer", "lat", "lon"),
        np.isfinite(two_layer["sand"])
        & np.isfinite(two_layer["silt"])
        & np.isfinite(two_layer["clay"])
        & np.isfinite(two_layer["bulk_density"]),
    )
    data_vars["active_mask"] = (("lat", "lon"), (tile_domain["mask"].values > 0).astype(np.int8))
    output = xr.Dataset(data_vars, coords={**coords, "source_layer": [1, 2]})
    output.attrs.update(
        {
            "product_id": "vic_soil_fao_wise_cosby_5m_v1",
            "product_stage": "prior_only_tile_intermediate",
            "not_a_complete_vic_parameter_file": "true",
            "silt_policy": "strict_missing",
            "source_archive": str(archive.resolve()),
        }
    )
    return output


def audit_prior_tile(dataset: xr.Dataset) -> dict[str, object]:
    """Return machine-readable structural and physical QA for a prior tile."""
    active = dataset["active_mask"] > 0
    variables = (
        "sand", "silt", "clay", "bulk_density", "soil_density", "Ksat",
        "porosity", "Wcr_FRACT", "Wpwp_FRACT", "depth", "init_moist",
    )
    missing = {
        name: int(dataset[name].where(active).isnull().sum()) for name in variables
    }
    closure = dataset["sand"] + dataset["silt"] + dataset["clay"] - 100.0
    storage = dataset["depth"].isel(nlayer=2) * dataset["porosity"].isel(nlayer=2) * 1000.0
    finite_hydraulic = np.isfinite(dataset["Wcr_FRACT"]) & np.isfinite(dataset["Wpwp_FRACT"])
    ordering_violations = (
        finite_hydraulic
        & (
            (dataset["Wpwp_FRACT"] < 0)
            | (dataset["Wpwp_FRACT"] > dataset["Wcr_FRACT"])
            | (dataset["Wcr_FRACT"] > 1)
        )
    )
    density_expected = dataset["bulk_density"] / (1.0 - dataset["porosity"])
    density_error = abs(dataset["soil_density"] - density_expected)
    structural_errors = []
    if dataset.sizes.get("nlayer") != 3:
        structural_errors.append("expected_three_layers")
    if int(ordering_violations.where(active).sum()) > 0:
        structural_errors.append("water_fraction_ordering_violation")
    if float(density_error.where(active).max(skipna=True)) > 1e-8:
        structural_errors.append("density_porosity_inconsistency")
    storage_error = abs(storage - 100.0).where(active)
    if float(storage_error.max(skipna=True)) > 1e-6:
        structural_errors.append("third_layer_storage_not_100_mm")
    source_invalid = {
        f"layer_{layer + 1}": int(((dataset["source_valid"].isel(source_layer=layer) == 0) & active).sum())
        for layer in range(2)
    }
    return {
        "schema_version": 1,
        "product_id": dataset.attrs.get("product_id"),
        "product_stage": dataset.attrs.get("product_stage"),
        "shape": {name: int(size) for name, size in dataset.sizes.items()},
        "active_cell_count": int(active.sum()),
        "active_source_invalid_cells": source_invalid,
        "active_silt_memberships": int(dataset["silt_membership"].where(active).sum()),
        "active_missing_value_count": missing,
        "texture_closure_max_abs_percent": float(abs(closure).where(active).max(skipna=True)),
        "third_layer_storage_max_abs_error_mm": float(storage_error.max(skipna=True)),
        "water_fraction_ordering_violation_count": int(ordering_violations.where(active).sum()),
        "structural_errors": structural_errors,
        "structural_ok": not structural_errors,
        "completeness_status": "needs_gapfill" if any(source_invalid.values()) else "complete",
    }
