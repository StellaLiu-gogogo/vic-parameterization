"""SoilGrids 2.0 tile decoding and continuous-Cosby intermediate products."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import xarray as xr

from .cosby import continuous_cosby_1984, remap_depth_intervals


SOILGRIDS_DEPTH_BOUNDS_M = np.array([0.0, 0.05, 0.15, 0.30, 0.60, 1.00, 2.00])
VIC_TARGET_DEPTH_BOUNDS_M = np.array([0.0, 0.30, 1.00, 2.00])


def decode_texture_g_per_kg(values: xr.DataArray | np.ndarray) -> np.ndarray:
    """Convert SoilGrids sand/silt/clay from g/kg to mass percent."""
    data = np.asarray(values, dtype=np.float64) / 10.0
    data[(data < 0) | (data > 100)] = np.nan
    return data


def decode_bulk_density_cg_cm3(values: xr.DataArray | np.ndarray) -> np.ndarray:
    """Convert SoilGrids bdod from cg/cm3 to kg/m3."""
    data = np.asarray(values, dtype=np.float64) * 10.0
    data[(data <= 0) | (data > 3000)] = np.nan
    return data


def close_texture_fractions(
    sand_percent: np.ndarray,
    silt_percent: np.ndarray,
    clay_percent: np.ndarray,
    *,
    maximum_adjustment_percent: float = 5.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Close independently predicted texture fractions with an explicit limit."""
    sand, silt, clay = np.broadcast_arrays(
        np.asarray(sand_percent, dtype=np.float64),
        np.asarray(silt_percent, dtype=np.float64),
        np.asarray(clay_percent, dtype=np.float64),
    )
    total = sand + silt + clay
    error = total - 100.0
    valid = (
        np.isfinite(total)
        & (total > 0)
        & (np.abs(error) <= maximum_adjustment_percent)
    )
    scale = np.divide(100.0, total, out=np.full_like(total, np.nan), where=valid)
    return sand * scale, silt * scale, clay * scale, error


def build_cosby_intermediate_tile(
    predictors: xr.Dataset,
    *,
    depth_dimension: str = "depth",
    source_bounds_m: np.ndarray = SOILGRIDS_DEPTH_BOUNDS_M,
    target_bounds_m: np.ndarray = VIC_TARGET_DEPTH_BOUNDS_M,
    texture_names: Mapping[str, str] | None = None,
) -> xr.Dataset:
    """Build three-layer PTF fields without pretending to be a full VIC file."""
    names = {"sand": "sand", "silt": "silt", "clay": "clay", "bdod": "bdod"}
    if texture_names:
        names.update(texture_names)
    missing = [source for source in names.values() if source not in predictors]
    if missing:
        raise ValueError(f"Missing SoilGrids predictors: {missing}")
    if depth_dimension not in predictors.dims:
        raise ValueError(f"Missing depth dimension: {depth_dimension}")
    if predictors.sizes[depth_dimension] != len(source_bounds_m) - 1:
        raise ValueError("SoilGrids tile must contain all six standard depth intervals")

    template = predictors[names["sand"]]
    depth_axis = template.get_axis_num(depth_dimension)
    sand, silt, clay, closure_error = close_texture_fractions(
        decode_texture_g_per_kg(predictors[names["sand"]]),
        decode_texture_g_per_kg(predictors[names["silt"]]),
        decode_texture_g_per_kg(predictors[names["clay"]]),
    )
    native = continuous_cosby_1984(sand, silt, clay)
    native["bulk_density"] = decode_bulk_density_cg_cm3(predictors[names["bdod"]])
    native["sand_percent"] = sand
    native["silt_percent"] = silt
    native["clay_percent"] = clay

    target_size = len(target_bounds_m) - 1
    target_coords = {
        dim: (np.arange(target_size) if dim == depth_dimension else template.coords[dim])
        for dim in template.dims
    }
    data_vars: dict[str, xr.DataArray] = {}
    for name, values in native.items():
        remapped = remap_depth_intervals(
            values, source_bounds_m, target_bounds_m, axis=depth_axis
        )
        data_vars[name] = xr.DataArray(
            remapped,
            dims=template.dims,
            coords=target_coords,
        )

    data_vars["Wfc_FRACT"] = data_vars["theta_fc"] / data_vars["porosity"]
    data_vars["Wpwp_FRACT"] = data_vars["theta_wp"] / data_vars["porosity"]
    data_vars["Wcr_FRACT"] = 0.7 * data_vars["theta_fc"] / data_vars["porosity"]
    non_depth_dims = tuple(dim for dim in template.dims if dim != depth_dimension)
    closure_axes = tuple(index for index, dim in enumerate(template.dims) if dim == depth_dimension)
    absolute_closure = np.abs(closure_error)
    closure_max = np.max(
        np.where(np.isfinite(absolute_closure), absolute_closure, -np.inf),
        axis=closure_axes,
    )
    closure_max[~np.isfinite(closure_max)] = np.nan
    data_vars["texture_closure_error_max_abs"] = xr.DataArray(
        closure_max,
        dims=non_depth_dims,
        coords={dim: template.coords[dim] for dim in non_depth_dims},
    )

    output = xr.Dataset(data_vars)
    output.attrs.update(
        {
            "product_stage": "soilgrids2_continuous_cosby_intermediate",
            "not_a_complete_vic_parameter_file": "true",
            "source_dataset": "SoilGrids 2.0 250m",
            "transfer_function": "continuous Cosby 1984 coefficients audited from MPR",
            "residual_moisture_transfer_function": (
                "Nauta MPR Cosby/Campbell retention curve evaluated at 1000000 kPa"
            ),
            "texture_closure_policy": "normalize only where absolute closure error <= 5 percentage points",
        }
    )
    return output
