"""Historical USDA texture-class lookup used by the Nijssen soil workflow."""

from __future__ import annotations

import numpy as np


# Exact rows from the archived cosby.1984.csv:
# class, name, Ksat (mm/day), porosity (%), field capacity (%), wilting point (%), b
_LOOKUP_ROWS = (
    (1, "sand", 4027.59, 33.9, 8.48363, 2.16007, 2.79),
    (2, "loamy sand", 1216.31, 42.1, 14.6062, 5.96258, 4.26),
    (3, "sandy loam", 451.903, 43.4, 22.3241, 9.9787, 4.74),
    (4, "loam", 291.773, 43.9, 28.7069, 13.8758, 5.25),
    (5, "silty loam", 242.686, 47.6, 36.1252, 17.6531, 5.33),
    (6, "sandy clay loam", 384.632, 40.4, 25.1932, 14.3365, 6.77),
    (7, "clay loam", 211.371, 46.5, 34.119, 21.385, 8.17),
    (8, "silty clay loam", 175.811, 46.4, 38.2801, 24.7106, 8.72),
    (9, "sandy clay", 623.799, 40.6, 29.2465, 20.4924, 10.73),
    (10, "silty clay", 116.157, 46.8, 37.4266, 25.9205, 10.39),
    (11, "clay", 84.1482, 46.8, 39.5168, 28.3967, 11.55),
)

TEXTURE_LOOKUP = {row[0]: row for row in _LOOKUP_ROWS}


def lookup_texture_class(texture_class: np.ndarray | int) -> dict[str, np.ndarray]:
    """Map USDA classes 1..12 to the historical Cosby table.

    Unknown values become NaN. Field capacity and wilting point are returned
    both as volumetric fractions and as VIC fractions of saturated storage.
    """
    classes = np.asarray(texture_class)
    shape = classes.shape
    outputs = {
        "Ksat": np.full(shape, np.nan, dtype=np.float64),
        "porosity": np.full(shape, np.nan, dtype=np.float64),
        "theta_fc": np.full(shape, np.nan, dtype=np.float64),
        "theta_wp": np.full(shape, np.nan, dtype=np.float64),
        "cosby_b": np.full(shape, np.nan, dtype=np.float64),
    }
    for class_id, _name, ksat_mm_day, porosity_percent, fc_percent, wp_percent, b in _LOOKUP_ROWS:
        selected = classes == class_id
        outputs["Ksat"][selected] = ksat_mm_day
        outputs["porosity"][selected] = porosity_percent / 100.0
        outputs["theta_fc"][selected] = fc_percent / 100.0
        outputs["theta_wp"][selected] = wp_percent / 100.0
        outputs["cosby_b"][selected] = b

    outputs["expt"] = 3.0 + 2.0 * outputs["cosby_b"]
    outputs["Wcr_FRACT"] = 0.8 * outputs["theta_fc"] / outputs["porosity"]
    outputs["Wpwp_FRACT"] = outputs["theta_wp"] / outputs["porosity"]
    return outputs


def average_texture_classes(texture_classes: tuple[int, ...]) -> dict[str, float]:
    """Reproduce texture2prop.awk averaging for a polygon-border class list."""
    if not texture_classes:
        raise ValueError("At least one texture class is required")
    membership = np.zeros((1, 12), dtype=bool)
    membership[0, np.asarray(texture_classes) - 1] = True
    values = lookup_texture_membership(membership)
    if np.isnan(values["Ksat"][0]):
        raise ValueError("Texture class list contains an unsupported class")
    return {name: float(field[0]) for name, field in values.items()}


def lookup_texture_membership(membership: np.ndarray) -> dict[str, np.ndarray]:
    """Average archived lookup properties for one or more polygon memberships."""
    members = np.asarray(membership, dtype=bool)
    if members.shape[-1] != 12:
        raise ValueError("Membership array must end with 12 USDA classes")
    available = members[..., :11]
    count = available.sum(axis=-1)
    raw = {
        "Ksat": np.array([row[2] for row in _LOOKUP_ROWS]),
        "porosity": np.array([row[3] / 100.0 for row in _LOOKUP_ROWS]),
        "theta_fc": np.array([row[4] / 100.0 for row in _LOOKUP_ROWS]),
        "theta_wp": np.array([row[5] / 100.0 for row in _LOOKUP_ROWS]),
        "cosby_b": np.array([row[6] for row in _LOOKUP_ROWS]),
    }
    outputs = {
        name: np.divide(
            np.sum(np.where(available, values, 0.0), axis=-1),
            count,
            out=np.full(count.shape, np.nan, dtype=np.float64),
            where=count > 0,
        )
        for name, values in raw.items()
    }
    outputs["expt"] = 3.0 + 2.0 * outputs["cosby_b"]
    outputs["Wcr_FRACT"] = 0.8 * outputs["theta_fc"] / outputs["porosity"]
    outputs["Wpwp_FRACT"] = outputs["theta_wp"] / outputs["porosity"]
    outputs["silt_membership"] = members[..., 11]
    outputs["hydraulic_class_count"] = count.astype(np.float64)
    return outputs


def aggregate_historical_surface(
    values: np.ndarray,
    factor: int,
    *,
    ocean_value: float = -2.0,
    void_value: float = -1.0,
) -> np.ndarray:
    """Reproduce the valid-pixel arithmetic aggregation in ``Scalesrf.c``."""
    data = np.asarray(values, dtype=np.float64)
    if data.ndim != 2 or factor <= 0:
        raise ValueError("values must be 2-D and factor must be positive")
    out_rows = data.shape[0] // factor
    out_cols = data.shape[1] // factor
    cropped = data[: out_rows * factor, : out_cols * factor]
    blocks = cropped.reshape(out_rows, factor, out_cols, factor).transpose(0, 2, 1, 3)
    ocean = np.isclose(blocks, ocean_value, atol=1e-7)
    void = np.isclose(blocks, void_value, atol=1e-7)
    valid = ~(ocean | void)
    count = valid.sum(axis=(2, 3))
    total = np.where(valid, blocks, 0.0).sum(axis=(2, 3))
    result = np.divide(
        total,
        count,
        out=np.full((out_rows, out_cols), void_value, dtype=np.float64),
        where=count > 0,
    )
    result[ocean.all(axis=(2, 3))] = ocean_value
    return result
