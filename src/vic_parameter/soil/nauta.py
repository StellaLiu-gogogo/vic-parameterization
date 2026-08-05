"""Controlled soil-only extraction from the audited Nauta MPR candidate."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import xarray as xr


REQUIRED_SOIL_VARIABLES = (
    "run_cell",
    "infilt",
    "Ds",
    "Dsmax",
    "Ws",
    "c",
    "expt",
    "Ksat",
    "init_moist",
    "phi_s",
    "elev",
    "depth",
    "avg_T",
    "dp",
    "bubble",
    "quartz",
    "bulk_density",
    "soil_density",
    "Wcr_FRACT",
    "Wpwp_FRACT",
    "Wfc_FRACT",
    "rough",
    "snow_rough",
    "annual_prec",
    "resid_moist",
    "fs_active",
)

ATTRIBUTE_CORRECTIONS: Mapping[str, Mapping[str, str]] = {
    "Ws": {
        "units": "mm",
        "long_name": "Nijssen baseflow parameter D3 stored in VIC variable Ws",
    },
    "Ds": {
        "units": "day-1",
        "long_name": "Nijssen baseflow parameter D1 stored in VIC variable Ds",
    },
    "Dsmax": {
        "units": "mm-2 day-1",
        "long_name": "Nijssen baseflow parameter D2 stored in VIC variable Dsmax",
    },
    "c": {
        "units": "1",
        "long_name": "Nijssen baseflow parameter D4 stored in VIC variable c",
    },
    "init_moist": {
        "standard_name": "soil_moisture_content",
        "units": "mm",
    },
    "phi_s": {
        "long_name": "soil saturated matric potential",
        "units": "m",
    },
}


def prepare_soil_only_dataset(
    source: xr.Dataset,
    *,
    selection: Mapping[str, slice] | None = None,
) -> xr.Dataset:
    """Select soil fields, correct proven metadata defects, and preserve values."""
    missing = [name for name in REQUIRED_SOIL_VARIABLES if name not in source]
    if missing:
        raise ValueError(f"Nauta candidate is missing required soil variables: {missing}")
    dataset = source[list(REQUIRED_SOIL_VARIABLES)]
    if selection:
        dataset = dataset.sel(selection)
    dataset = dataset.copy(deep=False)

    for name, corrections in ATTRIBUTE_CORRECTIONS.items():
        dataset[name].attrs = {**dataset[name].attrs, **corrections}
    dataset.attrs = {
        **source.attrs,
        "product_id": "nauta_mpr_extracted_v1",
        "route_family": "mpr_existing_product_extraction",
        "vic_driver": "image",
        "vic_source_commit": "c0350feb08831cc68c0a4c3a38ae806ebd95f4bf",
        "vic_baseflow_option": "NIJSSEN2001",
        "baseflow_parameter_semantics": "Ds:D1; Dsmax:D2; Ws:D3; c:D4",
        "soil_only_extraction": "true",
    }
    return dataset


def assert_values_preserved(source: xr.Dataset, extracted: xr.Dataset) -> None:
    """Fail if extraction changed any finite or missing source value."""
    for name in REQUIRED_SOIL_VARIABLES:
        expected = source[name].sel(
            {dim: extracted.coords[dim] for dim in extracted[name].dims if dim in extracted.coords}
        )
        actual = extracted[name]
        if not np.array_equal(expected.values, actual.values, equal_nan=True):
            raise ValueError(f"Extraction changed numeric values for {name}")
