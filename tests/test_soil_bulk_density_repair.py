import numpy as np
import xarray as xr

from vic_parameter.soil.bulk_density_repair import repair_missing_bulk_density


def test_repair_missing_bulk_density_is_explicit_and_active_only():
    dataset = xr.Dataset(
        {
            "active_mask": (("lat", "lon"), [[1, 0]]),
            "porosity": (("depth", "lat", "lon"), [[[0.4, 0.5]]]),
            "bulk_density": (("depth", "lat", "lon"), [[[np.nan, np.nan]]]),
        },
        coords={"depth": [0], "lat": [0.0], "lon": [0.0, 1.0]},
    )
    output = repair_missing_bulk_density(dataset)
    np.testing.assert_allclose(output.bulk_density.values[0, 0, 0], 1590.0)
    assert np.isnan(output.bulk_density.values[0, 0, 1])
    assert output.bulk_density_source_flag.values.tolist() == [[[2, 0]]]
    assert output.attrs["isolated_bulk_density_gapfill_count"] == 1
