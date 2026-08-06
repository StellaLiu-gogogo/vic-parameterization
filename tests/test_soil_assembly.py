import numpy as np
import xarray as xr

from vic_parameter.soil.assembly import assemble_image_soil_candidate


def test_assembly_derives_density_and_initial_storage_with_explicit_template():
    shape = (3, 1, 1)
    variables = {
        name: (("depth", "lat", "lon"), np.full(shape, 1.0))
        for name in (
            "expt", "Ksat", "phi_s", "bubble", "quartz", "bulk_density",
            "Wcr_FRACT", "Wpwp_FRACT", "Wfc_FRACT",
        )
    }
    variables["bulk_density"] = (("depth", "lat", "lon"), np.full(shape, 1200.0))
    variables["porosity"] = (("depth", "lat", "lon"), np.full(shape, 0.4))
    variables["soil_depth"] = (("nlayer", "lat", "lon"), np.full(shape, 0.5))
    for name, value in (("Ds", 0.01), ("Dsmax", 0.02), ("Ws", 50.0), ("c", 2.0)):
        variables[name] = (("lat", "lon"), [[value]])
    tile = xr.Dataset(variables, coords={"depth": [0, 1, 2], "nlayer": [1, 2, 3], "lat": [0.0], "lon": [0.0]})
    tile.attrs.update({
        "vic_baseflow_option": "NIJSSEN2001",
        "baseflow_parameter_semantics": "Ds:D1; Dsmax:D2; Ws:D3; c:D4",
        "baseflow_runtime_used_when_GWM_true": "false",
        "soil_depth_observation_based": "false",
    })
    template_vars = {}
    for name in ("run_cell", "infilt", "elev", "avg_T", "dp", "rough", "snow_rough", "annual_prec", "fs_active"):
        template_vars[name] = (("lat", "lon"), [[1.0]])
    template_vars["resid_moist"] = (("nlayer", "lat", "lon"), np.zeros(shape))
    template = xr.Dataset(template_vars, coords={"nlayer": [1, 2, 3], "lat": [0.0], "lon": [0.0]})
    output = assemble_image_soil_candidate(tile, template)
    np.testing.assert_allclose(output.soil_density, 2000.0)
    np.testing.assert_allclose(output.init_moist, 200.0)
    assert output.attrs["soil_depth_observation_based"] == "false"
    assert output.resid_moist.attrs["parameter_source"] == "explicit image-driver template"
