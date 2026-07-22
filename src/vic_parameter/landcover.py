"""Assemble annual MODIS land cover into static and dynamic VIC Cv fields."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import xarray as xr


def assemble_cv(annual: Sequence[xr.Dataset]) -> tuple[xr.Dataset, xr.Dataset]:
    """Return annual dynamic Cv and coverage-weighted static Cv.

    Input class fractions are fractions of full target-cell area. Cv is
    normalized over the valid classified fraction, so vegetation classes close
    to one wherever a year has classified support. No small-fraction threshold
    or domain mask is applied at this intermediate stage.
    """
    if not annual:
        raise ValueError("No annual land-cover datasets supplied")
    pieces = []
    for dataset in annual:
        required = {"class_fraction", "valid_fraction"}
        if not required.issubset(dataset.data_vars):
            raise KeyError(f"Annual dataset lacks {sorted(required - set(dataset.data_vars))}")
        if "year" not in dataset.attrs:
            raise ValueError("Annual dataset lacks year attribute")
        piece = dataset[["class_fraction", "valid_fraction"]].rename(
            land_cover_class="veg_class"
        )
        piece = piece.assign_coords(
            veg_class=(piece.veg_class.values + 1).astype("int16")
        ).expand_dims(year=[int(dataset.attrs["year"])])
        pieces.append(piece)
    source = xr.concat(pieces, dim="year", join="exact").sortby("year")
    years = source.year.values
    if len(np.unique(years)) != len(years):
        raise ValueError("Duplicate land-cover year")
    if not np.array_equal(years, np.arange(years[0], years[-1] + 1)):
        raise ValueError("Dynamic land-cover series has missing years")

    dynamic_cv = xr.where(
        source.valid_fraction > 0,
        source.class_fraction / source.valid_fraction,
        np.nan,
    ).transpose("year", "veg_class", "lat", "lon").astype("float32")
    dynamic_cv.name = "Cv"
    dynamic = xr.Dataset(
        {
            "Cv": dynamic_cv,
            "valid_fraction": source.valid_fraction.astype("float32"),
        },
        attrs={
            "title": "Annual dynamic MODIS LC_Type2 fractions for VIC",
            "class_mapping": "VIC veg_class = MODIS LC_Type2 + 1",
            "normalization": "class_fraction / valid classified target-cell fraction",
            "small_fraction_threshold": "none",
            "domain_mask_applied": "none; intermediate full-grid product",
        },
    )
    support = source.valid_fraction.sum("year", dtype="float64")
    static_cv = xr.where(
        support > 0,
        source.class_fraction.sum("year", dtype="float64") / support,
        np.nan,
    ).transpose("veg_class", "lat", "lon").astype("float32")
    static_cv.name = "Cv"
    static = xr.Dataset(
        {
            "Cv": static_cv,
            "valid_year_equivalents": support.astype("float32"),
            "valid_year_count": (source.valid_fraction > 0).sum("year").astype("uint8"),
        },
        attrs={
            "title": "2003-2022 static MODIS LC_Type2 fractions for VIC",
            "class_mapping": "VIC veg_class = MODIS LC_Type2 + 1",
            "temporal_weighting": "sum(class_fraction) / sum(valid_fraction)",
            "small_fraction_threshold": "none",
            "domain_mask_applied": "none; intermediate full-grid product",
            "source_start_year": int(years[0]),
            "source_end_year": int(years[-1]),
        },
    )
    return dynamic, static


def cv_closure_report(dataset: xr.Dataset) -> dict:
    cv = dataset.Cv.values
    sums = np.nansum(cv, axis=dataset.Cv.get_axis_num("veg_class"))
    active = np.isfinite(cv).any(axis=dataset.Cv.get_axis_num("veg_class"))
    errors = np.abs(sums[active] - 1.0)
    return {
        "active_compositions": int(active.sum()),
        "maximum_cv_closure_error": float(errors.max()) if errors.size else None,
        "mean_cv_closure_error": float(errors.mean()) if errors.size else None,
        "minimum_cv": float(np.nanmin(cv)),
        "maximum_cv": float(np.nanmax(cv)),
        "negative_cv_cells": int((cv < 0).sum()),
        "above_one_cv_cells": int((cv > 1).sum()),
    }


def expand_annual_cv_to_monthly(dynamic: xr.Dataset) -> xr.Dataset:
    """Repeat each observed annual Cv for 12 months without interpolation."""
    if "year" not in dynamic.dims or "Cv" not in dynamic:
        raise ValueError("Expected annual dynamic dataset with year and Cv")
    pieces = []
    for year in dynamic.year.values:
        for month in range(1, 13):
            piece = dynamic.sel(year=year, drop=True).expand_dims(
                time=[np.datetime64(f"{int(year):04d}-{month:02d}-01")]
            )
            pieces.append(piece)
    result = xr.concat(pieces, dim="time", join="exact")
    result.attrs.update(dynamic.attrs)
    result.attrs.update(
        temporal_form="monthly interface representation of annual observations",
        monthly_expansion="annual Cv repeated unchanged for all 12 months; no interpolation",
    )
    return result
