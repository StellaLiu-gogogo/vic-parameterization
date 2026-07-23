"""Memory-bounded class-conditioned monthly aggregation for one MODIS tile-year."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import xarray as xr

from .class_conditioned import aggregate_by_vegetation_class
from .continuous import CONTINUOUS_PRODUCTS
from .temporal import monthly_contributions


DOY_PATTERN = re.compile(r"\.A\d{4}(?P<doy>\d{3})\.")
PRODUCT_KEYS = {
    "MCD15A2H": "MCD15A2H_LAI",
    "MCD43A3": "MCD43A3_WSA",
    "MOD13A1": "MOD13A1_NDVI",
}


def _doy(path: Path) -> int:
    match = DOY_PATTERN.search(path.name)
    if match is None:
        raise ValueError(f"Cannot parse MODIS DOY from {path}")
    return int(match.group("doy"))


def aggregate_tile_year_monthly(
    files: list[Path],
    land_cover_file: Path,
    *,
    product: str,
    year: int,
    oversample: int = 20,
    allowed_missing_doys: set[int] | None = None,
) -> xr.Dataset:
    """Process each HDF once and accumulate strict/usable calendar months."""
    if product not in PRODUCT_KEYS:
        raise ValueError(f"Unsupported product: {product}")
    paths = {_doy(path): path for path in files}
    month_lookup: dict[int, list[tuple[int, int]]] = {}
    expected_doys = set()
    for month in range(1, 13):
        for item in monthly_contributions(product, year, month):
            expected_doys.add(item.doy)
            month_lookup.setdefault(item.doy, []).append((month - 1, item.overlap_days))
    allowed_missing_doys = set() if allowed_missing_doys is None else set(allowed_missing_doys)
    unknown_allowed = allowed_missing_doys - expected_doys
    if unknown_allowed:
        raise ValueError(f"Allowed missing DOYs are not expected acquisitions: {sorted(unknown_allowed)}")
    required_doys = expected_doys - allowed_missing_doys
    if set(paths) != required_doys:
        raise ValueError(
            f"Unexpected DOYs for {product} {year}: missing={sorted(required_doys-set(paths))}, "
            f"extra={sorted(set(paths)-required_doys)}, "
            f"allowed_missing={sorted(allowed_missing_doys)}"
        )
    product_key = PRODUCT_KEYS[product]
    variable = CONTINUOUS_PRODUCTS[product_key].output_name
    numerators = denominators = temporal_days = None
    template = None
    for doy in sorted(paths):
        scene = aggregate_by_vegetation_class(
            paths[doy], land_cover_file, product=product_key, oversample=oversample
        )
        if template is None:
            template = scene
            shape = (12, 2, *scene[f"{variable}_usable"].shape)
            numerators = np.zeros(shape, dtype="float64")
            denominators = np.zeros(shape, dtype="float64")
            temporal_days = np.zeros(shape, dtype="float32")
        for tier_index, tier in enumerate(("strict", "usable")):
            values = scene[f"{variable}_{tier}"].values
            support = scene[f"class_valid_subcell_count_{tier}"].values.astype("float64")
            valid = np.isfinite(values) & (support > 0)
            for month_index, days in month_lookup[doy]:
                weight = np.where(valid, support * days, 0.0)
                numerators[month_index, tier_index] += np.nan_to_num(values) * weight
                denominators[month_index, tier_index] += weight
                temporal_days[month_index, tier_index] += valid.astype("float32") * days
        if scene is not template:
            scene.close()
    if template is None:
        raise ValueError("No source observations")
    data_vars = {}
    for tier_index, tier in enumerate(("strict", "usable")):
        means = np.full(numerators[:, tier_index].shape, np.nan, dtype="float32")
        np.divide(
            numerators[:, tier_index], denominators[:, tier_index],
            out=means, where=denominators[:, tier_index] > 0,
        )
        data_vars[f"{variable}_{tier}"] = (
            ("month", "veg_class", "lat", "lon"), means,
            {"units": template[f"{variable}_{tier}"].attrs.get("units", "1")},
        )
        data_vars[f"weighted_subcell_days_{tier}"] = (
            ("month", "veg_class", "lat", "lon"),
            denominators[:, tier_index].astype("float32"),
        )
        data_vars[f"valid_temporal_days_{tier}"] = (
            ("month", "veg_class", "lat", "lon"), temporal_days[:, tier_index]
        )
    result = xr.Dataset(
        data_vars,
        coords={
            "month": np.arange(1, 13, dtype="int16"),
            "veg_class": template.veg_class.values,
            "lat": template.lat.values,
            "lon": template.lon.values,
        },
        attrs={
            "title": f"Monthly class-conditioned {product} pilot",
            "product": product,
            "year": year,
            "source_observations": len(files),
            "allowed_missing_doys": ",".join(str(doy) for doy in sorted(allowed_missing_doys)),
            "temporal_weighting": "calendar overlap days * valid subcell count",
            "qa_tiers": "strict and usable retained for production-tier decision",
            "oversample": oversample,
        },
    )
    template.close()
    return result
