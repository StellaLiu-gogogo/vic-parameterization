"""Streaming monthly comparison of two class-conditioned albedo QA methods."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import xarray as xr

from .albedo_methods import aggregate_dropper_albedo
from .class_conditioned import aggregate_by_vegetation_class


DOY_PATTERN = re.compile(r"\.A\d{4}(?P<doy>\d{3})\.")
JULY_DROPPER_DAY_FRACTIONS = {177: 3 / 8, 185: 1.0, 193: 1.0, 201: 1.0, 209: 4 / 8}


def _doy(path: Path) -> int:
    match = DOY_PATTERN.search(path.name)
    if match is None:
        raise ValueError(f"Cannot parse MODIS day of year: {path}")
    return int(match.group("doy"))


def compare_july_2003(
    albedo_files: list[Path],
    lai_files: list[Path],
    land_cover_file: Path,
    *,
    oversample: int = 20,
) -> tuple[xr.Dataset, dict]:
    """Aggregate daily-own-QA and legacy-weighted WSA albedo for July 2003."""
    albedo_by_doy = {_doy(path): path for path in albedo_files}
    lai_by_doy = {_doy(path): path for path in lai_files}
    expected_albedo_doys = {177, *range(182, 213)}
    if set(albedo_by_doy) != expected_albedo_doys:
        raise ValueError(
            "Albedo route requires A177 plus every July day (DOY 182..212); "
            f"found {sorted(albedo_by_doy)}"
        )
    if sorted(lai_by_doy) != sorted(JULY_DROPPER_DAY_FRACTIONS):
        raise ValueError(f"Unexpected MCD15 dates: {sorted(lai_by_doy)}")
    missing_albedo = sorted(set(lai_by_doy) - set(albedo_by_doy))
    if missing_albedo:
        raise ValueError(f"Missing matching albedo dates: {missing_albedo}")

    # The caller supplies the five Dropper dates as an extended albedo list;
    # own-QA uses only DOY 182..212.
    template = None
    own_sum = own_support = None
    for doy in range(182, 213):
        scene = aggregate_by_vegetation_class(
            albedo_by_doy[doy], land_cover_file,
            product="MCD43A3_WSA", oversample=oversample,
        )
        values = scene.albedo_wsa_usable.values
        support = scene.class_valid_subcell_count_usable.values.astype("float64")
        if template is None:
            template = scene
            own_sum = np.zeros(values.shape, dtype="float64")
            own_support = np.zeros(values.shape, dtype="float64")
        own_sum += np.nan_to_num(values, nan=0.0) * support
        own_support += support
        if scene is not template:
            scene.close()

    dropper_sum = np.zeros_like(own_sum)
    dropper_support = np.zeros_like(own_support)
    for doy, time_fraction in JULY_DROPPER_DAY_FRACTIONS.items():
        scene = aggregate_dropper_albedo(
            albedo_by_doy[doy], lai_by_doy[doy], land_cover_file,
            oversample=oversample,
        )
        values = scene.albedo_wsa_dropper.values
        support = scene.dropper_weight_sum.values.astype("float64") * time_fraction
        dropper_sum += np.nan_to_num(values, nan=0.0) * support
        dropper_support += support
        scene.close()

    own_mean = np.full(own_sum.shape, np.nan, dtype="float32")
    dropper_mean = np.full(dropper_sum.shape, np.nan, dtype="float32")
    np.divide(own_sum, own_support, out=own_mean, where=own_support > 0)
    np.divide(dropper_sum, dropper_support, out=dropper_mean, where=dropper_support > 0)
    difference = dropper_mean - own_mean
    common = np.isfinite(difference)
    values = difference[common]
    result = xr.Dataset(
        {
            "albedo_wsa_own_qa": (("veg_class", "lat", "lon"), own_mean),
            "albedo_wsa_dropper": (("veg_class", "lat", "lon"), dropper_mean),
            "difference": (("veg_class", "lat", "lon"), difference),
            "own_valid_subcell_days": (("veg_class", "lat", "lon"), own_support.astype("float32")),
            "dropper_weighted_subcells": (("veg_class", "lat", "lon"), dropper_support.astype("float32")),
        },
        coords={"veg_class": template.veg_class, "lat": template.lat, "lon": template.lon},
        attrs={
            "title": "July 2003 class-conditioned WSA albedo method comparison",
            "difference_definition": "Dropper-compatible minus MCD43-own-QA",
            "own_qa_dates": "daily DOY 182..212",
            "dropper_dates_and_fractions": str(JULY_DROPPER_DAY_FRACTIONS),
            "oversample": oversample,
        },
    )
    statistics = {
        "common_class_cells": int(common.sum()),
        "own_qa_class_cells": int(np.isfinite(own_mean).sum()),
        "dropper_class_cells": int(np.isfinite(dropper_mean).sum()),
        "mean_difference_dropper_minus_own": float(values.mean()),
        "mean_absolute_difference": float(np.abs(values).mean()),
        "p95_absolute_difference": float(np.quantile(np.abs(values), 0.95)),
        "maximum_absolute_difference": float(np.abs(values).max()),
    }
    template.close()
    return result, statistics
