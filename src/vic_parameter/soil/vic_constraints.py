"""Apply explicit VIC image-driver constraints to completed soil tiles."""

from __future__ import annotations

import numpy as np
import xarray as xr


def apply_vic_moisture_constraints(
    dataset: xr.Dataset, defaults: dict[str, object]
) -> xr.Dataset:
    """Use a bounded critical-moisture definition and repair invalid legacy values."""
    output = dataset.copy(deep=True)
    active2 = np.asarray(dataset["active_mask"], dtype=bool)
    active = np.broadcast_to(active2, dataset["Wcr_FRACT"].shape)
    flags = np.asarray(dataset["soil_parameter_source_flag"], dtype=np.uint8).copy()
    original_flags = flags.copy()
    wp = np.asarray(dataset["Wpwp_FRACT"], dtype=np.float64).copy()
    wfc = np.asarray(dataset["Wfc_FRACT"], dtype=np.float64).copy()
    wcr = np.asarray(dataset["Wcr_FRACT"], dtype=np.float64).copy()
    porosity = np.asarray(dataset["porosity"], dtype=np.float64)
    residual = np.asarray(dataset["resid_moist"], dtype=np.float64)

    invalid_moisture = active & (
        ~np.isfinite(wp) | ~np.isfinite(wfc) | (wp <= 0) | (wfc <= 0) | (wp > wfc)
    )
    latitude = np.abs(np.asarray(dataset.lat))[:, None]
    bands = {
        "tropical": latitude < 23.5,
        "temperate": (latitude >= 23.5) & (latitude < 60),
        "high_latitude": latitude >= 60,
    }
    for layer in range(3):
        for band, band2 in bands.items():
            selected = invalid_moisture[layer] & np.broadcast_to(band2, active2.shape)
            if not np.any(selected):
                continue
            wp[layer][selected] = defaults["defaults"][band]["Wpwp_FRACT"][layer]
            wfc[layer][selected] = defaults["defaults"][band]["Wfc_FRACT"][layer]
            flags[layer][selected] = 5

    invalid_residual = active & (
        ~np.isfinite(residual) | (residual < 0) | (residual >= porosity)
    )
    if np.any(invalid_residual):
        raise ValueError("Invalid residual moisture remains before VIC constraints")
    theta_wp = wp * porosity
    wilting_below_residual = active & (theta_wp <= residual)
    wp[wilting_below_residual] = (
        residual[wilting_below_residual] + 1e-6
    ) / porosity[wilting_below_residual]
    if np.any(active & (wp > wfc)):
        raise ValueError("Residual-moisture correction would place wilting above field capacity")

    cosby_or_default = active & np.isin(flags, (1, 2, 3, 5))
    wcr[cosby_or_default] = wp[cosby_or_default] + 0.7 * (
        wfc[cosby_or_default] - wp[cosby_or_default]
    )
    critical_below_wilting = active & (wcr <= wp)
    wcr[critical_below_wilting] = wp[critical_below_wilting] + (
        1e-6 / porosity[critical_below_wilting]
    )
    if np.any(active & (wcr > wfc)):
        raise ValueError("Critical-moisture repair would place Wcr above field capacity")

    phi = np.asarray(dataset["phi_s"], dtype=np.float64).copy()
    invalid_phi = active & (~np.isfinite(phi) | (phi <= 0))
    if np.any(invalid_phi & (original_flags != 4)):
        raise ValueError("Invalid phi_s exists outside the historical compatibility source")
    phi[invalid_phi] = 0.0
    phi_flag = np.zeros(phi.shape, dtype=np.uint8)
    phi_flag[active & ~invalid_phi] = 1
    phi_flag[invalid_phi] = 2

    for name, values in (("Wpwp_FRACT", wp), ("Wfc_FRACT", wfc), ("Wcr_FRACT", wcr), ("phi_s", phi)):
        output[name] = xr.DataArray(
            values, dims=dataset[name].dims, coords=dataset[name].coords,
            attrs=dict(dataset[name].attrs),
        )
    output["Wcr_FRACT"].attrs["definition"] = "Wpwp_FRACT + 0.7*(Wfc_FRACT-Wpwp_FRACT) for Cosby/default sources"
    output["phi_s"].attrs["historical_missing_compatibility_value"] = "0; field is read but not used by current VIC source"
    output["phi_s_compatibility_flag"] = xr.DataArray(
        phi_flag, dims=dataset["phi_s"].dims, coords=dataset["phi_s"].coords,
        attrs={
            "flag_values": np.array([0, 1, 2], dtype=np.uint8),
            "flag_meanings": "inactive parameterized historical_missing_unused_zero",
        },
    )
    output["soil_parameter_source_flag"] = xr.DataArray(
        flags, dims=dataset["soil_parameter_source_flag"].dims,
        coords=dataset["soil_parameter_source_flag"].coords,
        attrs=dict(dataset["soil_parameter_source_flag"].attrs),
    )
    output.attrs.update({
        "vic_critical_moisture_definition": "Wpwp + 0.7*(Wfc-Wpwp) for source flags 1,2,3,5",
        "vic_moisture_invalid_default_count": int(invalid_moisture.sum()),
        "phi_s_historical_unused_zero_count": int(invalid_phi.sum()),
        "vic_wilting_raised_above_residual_count": int(wilting_below_residual.sum()),
        "vic_critical_moisture_raised_above_wilting_count": int(
            critical_below_wilting.sum()
        ),
        "residual_moisture_policy": (
            "SoilGrids and FAO/WISE use Nauta MPR Cosby/Campbell formula; unresolved "
            "cells use the separately flagged fallback residual; Wpwp is raised only "
            "where theta_wp < residual"
        ),
    })
    return output
