import numpy as np
import xarray as xr

from vic_parameter.soil.nauta import (
    REQUIRED_SOIL_VARIABLES,
    assert_values_preserved,
    prepare_soil_only_dataset,
)


def _source_dataset():
    variables = {}
    layered = {
        "expt",
        "Ksat",
        "init_moist",
        "phi_s",
        "depth",
        "bubble",
        "quartz",
        "bulk_density",
        "soil_density",
        "Wcr_FRACT",
        "Wpwp_FRACT",
        "Wfc_FRACT",
        "resid_moist",
    }
    for index, name in enumerate(REQUIRED_SOIL_VARIABLES):
        if name in layered:
            variables[name] = (("nlayer", "lat", "lon"), np.full((3, 2, 2), index + 1.0))
        else:
            variables[name] = (("lat", "lon"), np.full((2, 2), index + 1.0))
    variables["Cv"] = (("veg_class", "lat", "lon"), np.ones((2, 2, 2)))
    return xr.Dataset(
        variables,
        coords={"nlayer": [0, 1, 2], "lat": [0.0, 1.0], "lon": [10.0, 11.0], "veg_class": [1, 2]},
    )


def test_nauta_extraction_is_soil_only_and_value_preserving():
    source = _source_dataset()
    extracted = prepare_soil_only_dataset(source)
    assert "Cv" not in extracted
    assert set(extracted.data_vars) == set(REQUIRED_SOIL_VARIABLES)
    assert extracted.attrs["vic_baseflow_option"] == "NIJSSEN2001"
    assert extracted["Ws"].attrs["units"] == "mm"
    assert_values_preserved(source, extracted)


def test_nauta_extraction_supports_small_coordinate_tile():
    source = _source_dataset()
    extracted = prepare_soil_only_dataset(
        source, selection={"lat": slice(0.0, 0.0), "lon": slice(10.0, 10.0)}
    )
    assert extracted.sizes["lat"] == 1
    assert extracted.sizes["lon"] == 1
