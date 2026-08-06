import numpy as np
import xarray as xr

from vic_parameter.soil.effective_depth import (
    attach_nijssen_effective_depth,
    audit_nijssen_effective_depth,
)


def _tile():
    return xr.Dataset(
        {
            "porosity": (
                ("depth", "lat", "lon"),
                np.full((3, 1, 2), 0.4),
            )
        },
        coords={"depth": [1, 2, 3], "lat": [0.0416666667], "lon": [0.0416666667, 0.5416666667]},
    )


def _rows():
    return np.array(
        [(0.25, 0.25, 0.3, 1.7)],
        dtype=[("lat", "f8"), ("lon", "f8"), ("depth[1]", "f8"), ("depth[2]", "f8")],
    )


def test_attach_depth_preserves_missing_parent_and_semantics():
    output = attach_nijssen_effective_depth(
        _tile(), _rows(), maximum_nearest_distance_km=10.0
    )
    assert output.soil_depth.attrs["observation_based"] == "false"
    assert output.attrs["soil_depth_calibratable_layer"] == "2"
    np.testing.assert_allclose(output.soil_depth[:, 0, 0], [0.3, 1.7, 0.25])
    np.testing.assert_allclose(output.soil_depth[:, 0, 1], [0.3, 0.7, 0.25])
    np.testing.assert_array_equal(output.soil_depth_source_class, [[1, 3]])


def test_effective_depth_audit_passes_and_reports_source_gap():
    report = audit_nijssen_effective_depth(
        attach_nijssen_effective_depth(_tile(), _rows(), maximum_nearest_distance_km=10.0)
    )
    assert report["ok"]
    assert report["source_counts"]["historical_parent"] == 1
    assert report["source_counts"]["uncalibrated_prior"] == 1
    assert report["bottom_storage_max_absolute_error_mm"] == 0.0


def test_effective_depth_audit_fails_ambiguous_observation_semantics():
    output = attach_nijssen_effective_depth(_tile(), _rows())
    output.attrs["soil_depth_observation_based"] = "true"
    report = audit_nijssen_effective_depth(output)
    assert not report["ok"]
    assert "soil_depth_must_be_declared_non_observation_based" in report["errors"]


def test_attach_depth_uses_nearest_inside_threshold():
    output = attach_nijssen_effective_depth(
        _tile(), _rows(), maximum_nearest_distance_km=100.0
    )
    np.testing.assert_allclose(output.soil_depth[:2, 0, 1], [0.3, 1.7])
    np.testing.assert_array_equal(output.soil_depth_source_class, [[1, 2]])
    assert 0 < output.soil_depth_nearest_distance_km[0, 1] < 100


def test_attach_depth_does_not_assign_ocean_without_porosity():
    tile = _tile()
    tile["porosity"][:, 0, 1] = np.nan
    output = attach_nijssen_effective_depth(tile, _rows())
    assert np.isnan(output.soil_depth[:, 0, 1]).all()
    assert output.soil_depth_source_class[0, 1] == 0
    assert audit_nijssen_effective_depth(output)["ok"]
