"""VIC image-driver baseflow option and file-semantic validation."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
import re

import numpy as np
import xarray as xr


class BaseflowOption(str, Enum):
    ARNO = "ARNO"
    NIJSSEN2001 = "NIJSSEN2001"


SEMANTIC_ATTRIBUTE = "baseflow_parameter_semantics"
OPTION_ATTRIBUTE = "vic_baseflow_option"
EXPECTED_NIJSSEN_SEMANTICS = "Ds:D1; Dsmax:D2; Ws:D3; c:D4"
EXPECTED_ARNO_SEMANTICS = "Ds:Ds; Dsmax:Dsmax; Ws:Ws; c:c"


@dataclass(frozen=True)
class BaseflowAudit:
    option: BaseflowOption
    semantics: str
    valid_cell_count: int
    errors: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.errors


def read_image_global_baseflow(path: str | Path) -> BaseflowOption:
    """Read the active BASEFLOW option from a VIC image global parameter file."""
    selected: list[str] = []
    for raw_line in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw_line.split("#", 1)[0].strip()
        match = re.match(r"^BASEFLOW\s+(\S+)\s*$", line, flags=re.IGNORECASE)
        if match:
            selected.append(match.group(1).upper())
    if not selected:
        raise ValueError("No active BASEFLOW entry found")
    if len(set(selected)) != 1:
        raise ValueError(f"Conflicting BASEFLOW entries found: {selected}")
    try:
        return BaseflowOption(selected[0])
    except ValueError as exc:
        raise ValueError(f"Unsupported image-driver BASEFLOW option: {selected[0]}") from exc


def nijssen_to_internal_arno(
    d1: np.ndarray | float,
    d2: np.ndarray | float,
    d3_mm: np.ndarray | float,
    d4: np.ndarray | float,
    max_moist_mm: np.ndarray | float,
) -> dict[str, np.ndarray]:
    """Apply the conversion in shared_image/vic_init.c at commit c0350feb."""
    ds = np.asarray(d1, dtype=np.float64)
    dsmax = np.asarray(d2, dtype=np.float64)
    ws = np.asarray(d3_mm, dtype=np.float64)
    c = np.asarray(d4, dtype=np.float64)
    max_moist = np.asarray(max_moist_mm, dtype=np.float64)
    ds, dsmax, ws, c, max_moist = np.broadcast_arrays(ds, dsmax, ws, c, max_moist)
    if np.any((max_moist <= 0) | (ws <= 0) | (ws >= max_moist)):
        raise ValueError("Nijssen D3 must be between zero and bottom-layer max_moist")
    converted_dsmax = dsmax * (1.0 / (max_moist - ws)) ** (-c) + ds * max_moist
    converted_ds = ds * ws / converted_dsmax
    converted_ws = ws / max_moist
    return {"Ds": converted_ds, "Dsmax": converted_dsmax, "Ws": converted_ws, "c": c}


def validate_baseflow_semantics(
    dataset: xr.Dataset,
    configured_option: BaseflowOption | str,
    *,
    require_metadata: bool = True,
) -> BaseflowAudit:
    """Validate semantic metadata and conservative physical ranges."""
    option = BaseflowOption(configured_option)
    errors: list[str] = []
    for name in ("Ds", "Dsmax", "Ws", "c"):
        if name not in dataset:
            errors.append(f"missing variable: {name}")
    if errors:
        return BaseflowAudit(option, "", 0, tuple(errors))

    file_option = dataset.attrs.get(OPTION_ATTRIBUTE)
    semantics = str(dataset.attrs.get(SEMANTIC_ATTRIBUTE, ""))
    expected = (
        EXPECTED_NIJSSEN_SEMANTICS
        if option is BaseflowOption.NIJSSEN2001
        else EXPECTED_ARNO_SEMANTICS
    )
    if require_metadata and file_option != option.value:
        errors.append(f"{OPTION_ATTRIBUTE}={file_option!r}, expected {option.value!r}")
    if require_metadata and semantics != expected:
        errors.append(f"{SEMANTIC_ATTRIBUTE}={semantics!r}, expected {expected!r}")

    arrays = {name: np.asarray(dataset[name].values, dtype=np.float64) for name in ("Ds", "Dsmax", "Ws", "c")}
    finite = np.logical_and.reduce([np.isfinite(value) for value in arrays.values()])
    count = int(finite.sum())
    if count == 0:
        errors.append("no cells contain four finite baseflow parameters")
    elif option is BaseflowOption.ARNO:
        if np.any(finite & ((arrays["Ds"] < 0) | (arrays["Ds"] > 1))):
            errors.append("ARNO Ds must be within [0, 1]")
        if np.any(finite & (arrays["Dsmax"] <= 0)):
            errors.append("ARNO Dsmax must be positive")
        if np.any(finite & ((arrays["Ws"] <= 0) | (arrays["Ws"] >= 1))):
            errors.append("ARNO Ws must be within (0, 1)")
        if np.any(finite & (arrays["c"] <= 0)):
            errors.append("ARNO c must be positive")
    else:
        if np.any(finite & (arrays["Ds"] <= 0)):
            errors.append("Nijssen D1 (file Ds) must be positive")
        if np.any(finite & (arrays["Dsmax"] <= 0)):
            errors.append("Nijssen D2 (file Dsmax) must be positive")
        if np.any(finite & (arrays["Ws"] <= 0)):
            errors.append("Nijssen D3 (file Ws) must be positive in mm")
        if np.any(finite & (arrays["c"] <= 0)):
            errors.append("Nijssen D4 (file c) must be positive")
    return BaseflowAudit(option, semantics, count, tuple(errors))
