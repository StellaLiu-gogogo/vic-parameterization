"""Resolve final global soil gaps without importing MPR parameters."""

from __future__ import annotations

import numpy as np
import xarray as xr


def apply_historical_and_band_defaults(
    dataset: xr.Dataset, rows: np.ndarray, defaults: dict[str, object]
) -> xr.Dataset:
    """Replace unresolved cells by same-parent Nijssen or band defaults."""
    output = dataset.copy(deep=True)
    flags = np.asarray(output["soil_parameter_source_flag"]).copy()
    unresolved = flags == 4
    lat = np.asarray(output.lat)
    lon = np.asarray(output.lon)
    yy, xx = np.indices((lat.size, lon.size))
    source_key = (
        np.floor((rows["lat"] + 90) * 2).astype(np.int32) * 720
        + np.floor(np.mod(rows["lon"] + 180, 360) * 2).astype(np.int32)
    )
    order = np.argsort(source_key)
    sorted_key = source_key[order]
    target_key = (
        np.floor((lat[yy] + 90) * 2).astype(np.int32) * 720
        + np.floor(np.mod(lon[xx] + 180, 360) * 2).astype(np.int32)
    )
    positions = np.searchsorted(sorted_key, target_key)
    clipped = np.minimum(positions, sorted_key.size - 1)
    parent = (positions < sorted_key.size) & (sorted_key[clipped] == target_key)
    source_index = order[clipped]

    arrays = {name: np.asarray(output[name]).copy() for name in (
        "cosby_b", "expt", "Ksat", "porosity", "phi_s", "theta_fc", "theta_wp",
        "bubble", "quartz", "bulk_density", "Wfc_FRACT", "Wpwp_FRACT", "Wcr_FRACT",
        "resid_moist",
    )}
    historical_fields = {
        "expt": "N", "Ksat": "Ksat", "phi_s": "phi_s", "bubble": "bubble",
        "quartz": "quartz", "bulk_density": "bulk_density",
        "Wcr_FRACT": "Wcr", "Wpwp_FRACT": "Wp",
    }
    for layer in range(3):
        historical = unresolved[layer] & parent
        default = unresolved[layer] & ~parent
        idx = source_index[historical]
        for name, field in historical_fields.items():
            arrays[name][layer][historical] = rows[f"{field}[{layer + 1}]"][idx]
        bulk = rows[f"bulk_density[{layer + 1}]"][idx]
        density = rows[f"soil_density[{layer + 1}]"][idx]
        arrays["porosity"][layer][historical] = 1.0 - bulk / density
        arrays["Wfc_FRACT"][layer][historical] = arrays["Wcr_FRACT"][layer][historical] / 0.8
        arrays["theta_fc"][layer][historical] = arrays["Wfc_FRACT"][layer][historical] * arrays["porosity"][layer][historical]
        arrays["theta_wp"][layer][historical] = arrays["Wpwp_FRACT"][layer][historical] * arrays["porosity"][layer][historical]
        arrays["cosby_b"][layer][historical] = (arrays["expt"][layer][historical] - 3.0) / 2.0
        flags[layer][historical] = 4

        absolute_latitude = np.abs(lat[:, None])
        bands = {
            "tropical": absolute_latitude < 23.5,
            "temperate": (absolute_latitude >= 23.5) & (absolute_latitude < 60),
            "high_latitude": absolute_latitude >= 60,
        }
        for band, band_mask in bands.items():
            selected = default & np.broadcast_to(band_mask, default.shape)
            for name in ("expt", "Ksat", "porosity", "phi_s", "bubble", "quartz", "bulk_density", "Wfc_FRACT", "Wpwp_FRACT", "Wcr_FRACT", "resid_moist"):
                arrays[name][layer][selected] = defaults["defaults"][band][name][layer]
            arrays["theta_fc"][layer][selected] = arrays["Wfc_FRACT"][layer][selected] * arrays["porosity"][layer][selected]
            arrays["theta_wp"][layer][selected] = arrays["Wpwp_FRACT"][layer][selected] * arrays["porosity"][layer][selected]
            arrays["cosby_b"][layer][selected] = (arrays["expt"][layer][selected] - 3.0) / 2.0
            flags[layer][selected] = 5
            residual_default = (historical | default) & np.broadcast_to(
                band_mask, default.shape
            )
            arrays["resid_moist"][layer][residual_default] = defaults["defaults"][band]["resid_moist"][layer]

    for name, values in arrays.items():
        output[name] = xr.DataArray(values, dims=dataset[name].dims, coords=dataset[name].coords, attrs=dataset[name].attrs)
    output["soil_parameter_source_flag"] = xr.DataArray(
        flags, dims=dataset["soil_parameter_source_flag"].dims,
        coords=dataset["soil_parameter_source_flag"].coords,
        attrs={"flag_values": np.arange(6, dtype=np.uint8), "flag_meanings": "inactive soilgrids_continuous_cosby fao_wise_direct fao_wise_nearest historical_nijssen_same_parent climate_band_island_coastal_default"},
    )
    residual_source = np.zeros(flags.shape, dtype=np.uint8)
    residual_source[np.isin(flags, (1, 2, 3))] = 1
    residual_source[np.isin(flags, (4, 5))] = 2
    output["residual_moisture_source_flag"] = xr.DataArray(
        residual_source,
        dims=dataset["soil_parameter_source_flag"].dims,
        coords=dataset["soil_parameter_source_flag"].coords,
        attrs={
            "flag_values": np.array([0, 1, 2], dtype=np.uint8),
            "flag_meanings": "inactive texture_saxton latitude_band_coastal_default",
        },
    )
    if "soil_profile_source_flag" in output:
        profile_flags = np.asarray(output["soil_profile_source_flag"]).copy()
        if profile_flags.ndim == flags.ndim:
            historical_profile = flags == 4
            default_profile = flags == 5
        else:
            historical_profile = np.any(flags == 4, axis=0)
            default_profile = np.any(flags == 5, axis=0)
        profile_flags[historical_profile] = 4
        profile_flags[default_profile] = 5
        output["soil_profile_source_flag"] = xr.DataArray(
            profile_flags,
            dims=dataset["soil_profile_source_flag"].dims,
            coords=dataset["soil_profile_source_flag"].coords,
            attrs={
                "flag_values": np.arange(6, dtype=np.uint8),
                "flag_meanings": (
                    "inactive soilgrids_continuous_cosby fao_wise_direct "
                    "fao_wise_nearest historical_nijssen_same_parent "
                    "climate_band_island_coastal_default"
                ),
            },
        )
    output.attrs.update({
        "final_gapfill_policy": "same-parent Nijssen then latitude-band island/coastal median",
        "nauta_mpr_fallback_used": "false",
        "default_observation_based_at_target_cell": "false",
        "historical_residual_used": "false",
        "historical_residual_rejection_reason": (
            "archived values violate residual_moist < volumetric wilting moisture"
        ),
    })
    return output
