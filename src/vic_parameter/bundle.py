"""Safe assembly helpers for VIC parameter NetCDF bundles.

This module deliberately contains no scientific filling, threshold, or
vegetation-class decisions.  It only validates an explicit variable mapping
and copies data into a new, atomically published NetCDF file.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import netCDF4
import numpy as np


VIC_PARAMETER_CORE_VARIABLES = frozenset(
    {
        "run_cell",
        "elev",
        "AreaFract",
        "elevation",
        "Pfactor",
        "Cv",
        "Nveg",
        "LAI",
        "albedo",
        "fcanopy",
        "root_depth",
        "root_fract",
    }
)


@dataclass(frozen=True)
class VariableSource:
    """An explicit source NetCDF and variable for one output variable."""

    path: Path
    variable: str


def _copy_attributes(source, target, *, skip: set[str] | None = None) -> None:
    excluded = skip or set()
    for name in source.ncattrs():
        if name not in excluded:
            target.setncattr(name, source.getncattr(name))


def _assert_coordinate_match(template, source, dimension: str) -> None:
    if dimension not in source.variables or dimension not in template.variables:
        return
    expected = np.asarray(template[dimension][:])
    actual = np.asarray(source[dimension][:])
    if expected.shape != actual.shape or not np.array_equal(expected, actual):
        raise ValueError(f"coordinate mismatch for dimension {dimension}")


def validate_variable_mapping(
    template: netCDF4.Dataset,
    output_name: str,
    source: netCDF4.Dataset,
    source_name: str,
) -> None:
    """Validate dimensions and coordinates for one replacement variable."""
    if output_name not in template.variables:
        raise KeyError(f"template has no variable {output_name}")
    if source_name not in source.variables:
        raise KeyError(f"source has no variable {source_name}")
    expected = template[output_name]
    actual = source[source_name]
    if expected.dimensions != actual.dimensions:
        raise ValueError(
            f"{output_name} dimensions {expected.dimensions} do not match "
            f"{source_name} dimensions {actual.dimensions}"
        )
    if expected.shape != actual.shape:
        raise ValueError(
            f"{output_name} shape {expected.shape} does not match "
            f"{source_name} shape {actual.shape}"
        )
    for dimension in expected.dimensions:
        _assert_coordinate_match(template, source, dimension)


def _copy_data(source, target) -> None:
    """Copy a variable without materializing a global 4-D field in memory."""
    def write(index, values) -> None:
        # Cast before filling so a target fill value cannot overflow the
        # source dtype (for example int8 -127 into float64 -9999).
        values = np.ma.asarray(values).astype(target.dtype)
        if np.ma.isMaskedArray(values) and np.any(np.ma.getmaskarray(values)):
            target_fill = getattr(target, "_FillValue", None)
            if target_fill is None:
                raise ValueError(
                    f"cannot copy masked values into {target.name} without a target _FillValue"
                )
            values = np.ma.filled(values, target_fill)
        target[index] = values

    if source.ndim == 0:
        target.assignValue(source.getValue())
        return
    if source.shape[0] == 0:
        return
    for index in range(source.shape[0]):
        write((index, Ellipsis), source[index, ...])


def assemble_parameter_bundle(
    template_path: Path,
    output_path: Path,
    replacements: dict[str, VariableSource],
    *,
    required_replacements: set[str] | frozenset[str] = frozenset(),
    compression_level: int = 4,
) -> None:
    """Create a new parameter bundle from a template and explicit replacements.

    Existing output and stale partial files are rejected.  The template is
    never modified.  ``required_replacements`` is the safety gate used by
    production callers to prevent silently retaining old scientific fields.
    """
    template_path = Path(template_path)
    output_path = Path(output_path)
    missing = set(required_replacements) - set(replacements)
    if missing:
        raise ValueError(f"required replacement variables are missing: {sorted(missing)}")
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite {output_path}")
    partial = output_path.with_suffix(output_path.suffix + ".partial")
    if partial.exists():
        raise FileExistsError(f"stale partial output exists: {partial}")
    if not 0 <= compression_level <= 9:
        raise ValueError("compression_level must be between 0 and 9")

    handles: dict[Path, netCDF4.Dataset] = {}
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with netCDF4.Dataset(template_path) as template:
            for replacement in replacements.values():
                path = Path(replacement.path)
                if path not in handles:
                    handles[path] = netCDF4.Dataset(path)
            for output_name, replacement in replacements.items():
                validate_variable_mapping(
                    template,
                    output_name,
                    handles[Path(replacement.path)],
                    replacement.variable,
                )

            with netCDF4.Dataset(partial, "w", format="NETCDF4") as output:
                for name, dimension in template.dimensions.items():
                    output.createDimension(name, None if dimension.isunlimited() else len(dimension))
                _copy_attributes(template, output)
                output.setncattr("assembly_template", str(template_path.resolve()))
                output.setncattr(
                    "explicit_replacements", " ".join(sorted(replacements))
                )

                for name, template_variable in template.variables.items():
                    if name in replacements:
                        replacement = replacements[name]
                        source_variable = handles[Path(replacement.path)][
                            replacement.variable
                        ]
                    else:
                        source_variable = template_variable
                    fill = getattr(template_variable, "_FillValue", None)
                    # Some legacy templates have no valid _FillValue even
                    # though a replacement source is masked.  In that case
                    # preserve the source mask by defining its fill value on
                    # the newly created target variable.
                    if fill is None:
                        fill = getattr(source_variable, "_FillValue", None)
                    if fill is None and "missing_value" in source_variable.ncattrs():
                        candidate = np.asarray(source_variable.getncattr("missing_value"))
                        if candidate.size == 1:
                            fill = candidate.reshape(()).item()
                    options = {}
                    if template_variable.ndim > 0 and name not in template.dimensions:
                        options = {
                            "zlib": True,
                            "complevel": compression_level,
                            "shuffle": True,
                        }
                    if fill is not None:
                        options["fill_value"] = fill
                    target = output.createVariable(
                        name,
                        template_variable.dtype,
                        template_variable.dimensions,
                        **options,
                    )
                    _copy_attributes(
                        template_variable, target, skip={"_FillValue"}
                    )
                    _copy_data(source_variable, target)
    except Exception:
        partial.unlink(missing_ok=True)
        raise
    finally:
        for handle in handles.values():
            handle.close()
    os.replace(partial, output_path)
