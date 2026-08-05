import numpy as np
import xarray as xr

from vic_parameter.soil.route_compare import VARIABLE_PAIRS, compare_tiles


def test_compare_tiles_controls_wcr_multiplier_semantics():
    coords_fao = {"nlayer": range(3), "lat": [0.5], "lon": [0.5]}
    coords_sg = {"depth": range(3), "lat": [0.5 + 1e-9], "lon": [0.5 - 1e-9]}
    fao_vars = {}
    sg_vars = {}
    for fao_name, sg_name in VARIABLE_PAIRS.values():
        fao_vars[fao_name] = (("nlayer", "lat", "lon"), np.ones((3, 1, 1)))
        sg_vars[sg_name] = (("depth", "lat", "lon"), np.full((3, 1, 1), 2.0))
    fao_vars["porosity"] = (("nlayer", "lat", "lon"), np.full((3, 1, 1), 0.5))
    fao_vars["theta_fc"] = (("nlayer", "lat", "lon"), np.full((3, 1, 1), 0.25))
    fao_vars["depth"] = (("nlayer", "lat", "lon"), np.array([0.3, 0.7, 0.2]).reshape(3, 1, 1))
    sg_vars["porosity"] = (("depth", "lat", "lon"), np.full((3, 1, 1), 0.5))
    sg_vars["theta_fc"] = (("depth", "lat", "lon"), np.full((3, 1, 1), 0.25))
    fao = xr.Dataset(fao_vars, coords=coords_fao)
    fao["active_mask"] = (("lat", "lon"), [[1]])
    sg = xr.Dataset(sg_vars, coords=coords_sg)

    result = compare_tiles(fao, sg)
    assert result["active_cell_count_2d"] == 1
    assert result["Wcr_FRACT_semantic_control"]["common_multiplier_0.8"]["bias"] == 0.0
    assert result["variables"]["Ksat"]["all_layers"]["count"] == 3
    assert "not depth-comparable" in result["layer_semantics"]["layer_2"]
