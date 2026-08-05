import numpy as np
import xarray as xr

from vic_parameter.soil.ptf_factorial import compare_ptfs


def test_compare_ptfs_reports_lookup_minus_continuous():
    shape = (3, 1, 1)
    continuous = xr.Dataset(
        {
            name: (("depth", "lat", "lon"), np.ones(shape))
            for name in ("Ksat", "porosity", "theta_fc", "theta_wp", "cosby_b", "expt")
        },
        coords={"depth": range(3), "lat": [0.5], "lon": [0.5]},
    )
    lookup = xr.Dataset(
        {
            name: (("depth", "lat", "lon"), np.full(shape, 2.0))
            for name in ("Ksat", "porosity", "theta_fc", "theta_wp", "cosby_b", "expt")
        },
        coords=continuous.coords,
    )
    lookup["silt_membership"] = (("depth", "lat", "lon"), np.zeros(shape))
    lookup["hydraulic_class_count"] = (("depth", "lat", "lon"), np.ones(shape))
    report = compare_ptfs(continuous, lookup)
    assert report["variables"]["Ksat"]["all_layers"]["bias"] == 1.0
    assert report["cells_without_hydraulic_class"] == 0
