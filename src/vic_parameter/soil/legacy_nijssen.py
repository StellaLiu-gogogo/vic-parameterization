"""Read-only parser for the historical 0.5-degree Nijssen soil table."""

from __future__ import annotations

from pathlib import Path

import numpy as np


def expand_compact_header(path: str | Path) -> tuple[str, ...]:
    """Reproduce Dropper's 48-token to 53-column header expansion."""
    tokens = Path(path).read_text(encoding="utf-8").split()
    if len(tokens) != 48:
        raise ValueError(f"Expected 48 compact header tokens, found {len(tokens)}")
    expanded = (
        tokens[:27]
        + [f"bubble[{i}]" for i in range(1, 4)]
        + [f"quartz[{i}]" for i in range(1, 4)]
        + tokens[29:48]
        + ["frozen_flag"]
    )
    if len(expanded) != 53:
        raise AssertionError("Historical header expansion must produce 53 fields")
    return tuple(expanded)


def read_rows(
    soil_path: str | Path,
    header_path: str | Path,
    *,
    max_rows: int | None = None,
) -> np.ndarray:
    """Read the historical numeric table with explicit expanded field names."""
    names = expand_compact_header(header_path)
    data = np.loadtxt(soil_path, max_rows=max_rows, ndmin=2)
    if data.shape[1] != len(names):
        raise ValueError(f"Soil table has {data.shape[1]} columns, expected {len(names)}")
    records = np.empty(data.shape[0], dtype=[(name, "f8") for name in names])
    for index, name in enumerate(names):
        records[name] = data[:, index]
    return records


def read_compact_rows(
    soil_path: str | Path,
    header_path: str | Path,
) -> np.ndarray:
    """Read a historical table whose columns match the compact header."""
    names = tuple(Path(header_path).read_text(encoding="utf-8").split())
    data = np.loadtxt(soil_path, ndmin=2)
    if data.shape[1] != len(names):
        raise ValueError(f"Soil table has {data.shape[1]} columns, expected {len(names)}")
    records = np.empty(data.shape[0], dtype=[(name, "f8") for name in names])
    for index, name in enumerate(names):
        records[name] = data[:, index]
    return records


def compare_parameter_tables(
    before: np.ndarray,
    after: np.ndarray,
    *,
    absolute_tolerance: float = 0.0051,
    relative_tolerance: float = 1e-6,
) -> dict[str, object]:
    """Summarize meaningful field changes between aligned parameter tables."""
    if before.dtype.names != after.dtype.names:
        raise ValueError("Parameter table schemas differ")
    if before.shape != after.shape:
        raise ValueError("Parameter table shapes differ")
    names = before.dtype.names or ()
    for coordinate in ("gridcell", "lat", "lon"):
        if coordinate in names and not np.array_equal(before[coordinate], after[coordinate]):
            raise ValueError(f"Tables are not aligned on {coordinate}")

    fields: dict[str, object] = {}
    for name in names:
        old = before[name]
        new = after[name]
        finite = np.isfinite(old) & np.isfinite(new)
        delta = new - old
        threshold = absolute_tolerance + relative_tolerance * np.abs(old)
        changed = finite & (np.abs(delta) > threshold)
        finite_delta = np.abs(delta[finite])
        fields[name] = {
            "changed_count": int(changed.sum()),
            "changed_fraction": float(changed.sum() / finite.sum()) if finite.any() else None,
            "absolute_delta_quantiles": (
                [float(value) for value in np.quantile(finite_delta, [0.5, 0.95, 1.0])]
                if finite_delta.size
                else None
            ),
            "before_range": (
                [float(np.min(old[finite])), float(np.max(old[finite]))] if finite.any() else None
            ),
            "after_range": (
                [float(np.min(new[finite])), float(np.max(new[finite]))] if finite.any() else None
            ),
        }
    return {
        "row_count": int(before.shape[0]),
        "absolute_tolerance": absolute_tolerance,
        "relative_tolerance": relative_tolerance,
        "fields": fields,
        "meaningfully_changed_fields": [
            name for name, audit in fields.items() if audit["changed_count"] > 0
        ],
    }


def audit_layer_construction(rows: np.ndarray) -> dict[str, object]:
    """Quantify the recovered historical layer-2/layer-3 construction rules."""
    copied_fields = (
        "N",
        "Ksat",
        "phi_s",
        "bulk_density",
        "soil_density",
        "Wcr",
        "Wp",
        "residual",
    )
    equality = {
        name: float(np.mean(rows[f"{name}[2]"] == rows[f"{name}[3]"]))
        for name in copied_fields
    }
    porosity = 1.0 - rows["bulk_density[3]"] / rows["soil_density[3]"]
    storage_mm = rows["depth[3]"] * porosity * 1000.0
    return {
        "row_count": int(rows.shape[0]),
        "layer2_layer3_exact_equality_fraction": equality,
        "depth_ranges_m": {
            f"layer_{layer}": [
                float(np.nanmin(rows[f"depth[{layer}]" ])),
                float(np.nanmax(rows[f"depth[{layer}]" ])),
            ]
            for layer in range(1, 4)
        },
        "layer3_saturated_storage_mm": {
            "minimum": float(np.nanmin(storage_mm)),
            "median": float(np.nanmedian(storage_mm)),
            "maximum": float(np.nanmax(storage_mm)),
            "fraction_within_0p1_mm_of_100": float(
                np.mean(np.isclose(storage_mm, 100.0, rtol=0.0, atol=0.1))
            ),
        },
    }
