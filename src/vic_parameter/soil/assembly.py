"""Fail-closed assembly of a VIC image-driver soil candidate."""

from __future__ import annotations

import numpy as np
import xarray as xr


GENERATED_3D = (
    "expt", "Ksat", "phi_s", "bubble", "quartz", "bulk_density",
    "Wcr_FRACT", "Wpwp_FRACT", "Wfc_FRACT",
)
TEMPLATE_VARIABLES = (
    "run_cell", "infilt", "elev", "avg_T", "dp", "rough", "snow_rough",
    "annual_prec", "fs_active", "resid_moist",
)


def _as_nlayer(variable: xr.DataArray) -> xr.DataArray:
    converted = variable.rename({"depth": "nlayer"})
    return converted.assign_coords(nlayer=np.arange(1, converted.sizes["nlayer"] + 1))


def assemble_image_soil_candidate(tile: xr.Dataset, template: xr.Dataset) -> xr.Dataset:
    """Assemble soil fields while retaining explicit template provenance."""
    required = set(GENERATED_3D) | {"porosity", "soil_depth", "Ds", "Dsmax", "Ws", "c"}
    if missing := sorted(required - set(tile.variables)):
        raise ValueError(f"Soil tile is missing generated fields: {missing}")
    if missing := sorted(set(TEMPLATE_VARIABLES) - set(template.variables)):
        raise ValueError(f"Template is missing required fields: {missing}")
    if not np.allclose(tile.lat, template.lat) or not np.allclose(tile.lon, template.lon):
        raise ValueError("Soil tile and template coordinates differ")

    output = xr.Dataset(coords={"nlayer": [1, 2, 3], "lat": tile.lat, "lon": tile.lon})
    for name in GENERATED_3D:
        output[name] = _as_nlayer(tile[name])
        output[name].attrs["parameter_source"] = "SoilGrids 2.0 plus continuous Cosby 1984"
    output["depth"] = tile["soil_depth"]
    output["depth"].attrs = dict(tile["soil_depth"].attrs)
    porosity = _as_nlayer(tile["porosity"])
    output["soil_density"] = output["bulk_density"] / (1.0 - porosity)
    output["soil_density"].attrs.update({"units": "kg m-3", "parameter_source": "bulk_density/(1-porosity)"})
    output["init_moist"] = (
        output["Wcr_FRACT"]
        * porosity
        * output["depth"]
        * 1000.0
    )
    output["init_moist"].attrs.update({"units": "mm", "parameter_source": "critical moisture storage prior"})
    for name in ("Ds", "Dsmax", "Ws", "c"):
        output[name] = tile[name]
        output[name].attrs = dict(tile[name].attrs)
    for name in TEMPLATE_VARIABLES:
        variable = template[name]
        if "depth" in variable.dims:
            variable = _as_nlayer(variable)
        output[name] = variable
        output[name].attrs = {**variable.attrs, "parameter_source": "explicit image-driver template"}

    for name in ("soil_depth_source_class", "soil_depth_nearest_distance_km", "baseflow_source_distance_km"):
        if name in tile:
            output[name] = tile[name]
    output.attrs.update(
        {
            "product_stage": "representative_image_driver_soil_candidate",
            "not_authorized_for_global_publication": "true",
            "soil_route": "SoilGrids2 continuous Cosby with Nijssen effective depth",
            "vic_driver": "image",
            "vic_baseflow_option": tile.attrs["vic_baseflow_option"],
            "baseflow_parameter_semantics": tile.attrs["baseflow_parameter_semantics"],
            "baseflow_runtime_used_when_GWM_true": tile.attrs.get(
                "baseflow_runtime_used_when_GWM_true", "unknown"
            ),
            "soil_depth_observation_based": tile.attrs["soil_depth_observation_based"],
        }
    )
    return output
