import numpy as np
import rasterio
from rasterio.transform import from_origin
import xarray as xr

from vic_parameter.soil.soilgrids_catalog import DEPTH_INTERVALS
from vic_parameter.soil.soilgrids_tiles import (
    PROPERTIES,
    aggregate_cosby_to_5min,
    audit_5min_tile,
    read_predictor_tile,
)


def test_read_predictor_tile_builds_depth_coordinate_and_flips_latitude(tmp_path):
    profile = {
        "driver": "GTiff",
        "height": 2,
        "width": 2,
        "count": 1,
        "dtype": "float32",
        "crs": "EPSG:4326",
        "transform": from_origin(0, 1, 0.5, 0.5),
        "nodata": -9999.0,
    }
    for property_name in PROPERTIES:
        for depth in DEPTH_INTERVALS:
            with rasterio.open(tmp_path / f"{property_name}_{depth}_mean.tif", "w", **profile) as dst:
                dst.write(np.ones((1, 2, 2), dtype=np.float32))
    output = read_predictor_tile(tmp_path)
    assert output.sizes == {"depth": 6, "lat": 2, "lon": 2}
    assert output.depth.values.tolist() == list(DEPTH_INTERVALS)
    assert np.all(np.diff(output.lat) > 0)


def test_aggregate_cosby_retains_ksat_alternatives_and_coverage():
    shape = (3, 4, 4)
    base = np.full(shape, 4.0)
    dataset = xr.Dataset(
        {
            "Ksat": (("depth", "lat", "lon"), base),
            "porosity": (("depth", "lat", "lon"), np.full(shape, 0.45)),
            "theta_fc": (("depth", "lat", "lon"), np.full(shape, 0.30)),
            "theta_wp": (("depth", "lat", "lon"), np.full(shape, 0.12)),
        },
        coords={"depth": range(3), "lat": [-0.75, -0.25, 0.25, 0.75], "lon": range(4)},
    )
    output = aggregate_cosby_to_5min(dataset, factor=2)
    assert output.sizes == {"depth": 3, "lat": 2, "lon": 2}
    np.testing.assert_allclose(output.Ksat, 4.0)
    np.testing.assert_allclose(output.Ksat_geometric, 4.0)
    np.testing.assert_allclose(output.Ksat_harmonic, 4.0)
    np.testing.assert_allclose(output.Ksat_valid_fraction, 1.0)


def test_aggregation_masks_cells_below_coverage_threshold():
    values = np.full((3, 2, 2), np.nan)
    values[:, 0, 0] = 1.0
    dataset = xr.Dataset(
        {"Ksat": (("depth", "lat", "lon"), values)},
        coords={"depth": range(3), "lat": [0.25, 0.75], "lon": [0.25, 0.75]},
    )
    output = aggregate_cosby_to_5min(dataset, factor=2, minimum_coverage=0.5)
    assert np.isnan(output.Ksat).all()
    np.testing.assert_allclose(output.Ksat_valid_fraction, 0.25)


def test_audit_reports_physical_ordering():
    dataset = xr.Dataset(
        {
            "sand_percent": ("depth", [40.0, 40.0, 40.0]),
            "silt_percent": ("depth", [40.0, 40.0, 40.0]),
            "clay_percent": ("depth", [20.0, 20.0, 20.0]),
            "porosity": ("depth", [0.45, 0.45, 0.45]),
            "theta_fc": ("depth", [0.3, 0.3, 0.3]),
            "theta_wp": ("depth", [0.1, 0.1, 0.1]),
            "resid_moist": ("depth", [0.05, 0.05, 0.05]),
            "Ksat": ("depth", [10.0, 10.0, 10.0]),
            "Ksat_valid_fraction": ("depth", [1.0, 1.0, 1.0]),
            "Ksat_geometric": ("depth", [9.0, 9.0, 9.0]),
            "Ksat_harmonic": ("depth", [8.0, 8.0, 8.0]),
        }
    )
    audit = audit_5min_tile(dataset)
    assert audit["structural_ok"]
    assert audit["scientific_ok"]
    assert audit["complete_for_tile"]
    assert set(audit["physical_violations"].values()) == {0}


def test_audit_rejects_structurally_valid_empty_tile():
    shape = (3, 1, 1)
    dataset = xr.Dataset(
        {
            name: (("depth", "lat", "lon"), np.full(shape, np.nan))
            for name in (
                "sand_percent", "silt_percent", "clay_percent", "porosity",
                "theta_fc", "theta_wp", "resid_moist", "Ksat", "Ksat_valid_fraction",
                "Ksat_geometric", "Ksat_harmonic",
            )
        }
    )
    audit = audit_5min_tile(dataset)
    assert audit["structural_ok"]
    assert not audit["scientific_ok"]
    assert audit["completeness_status"] == "empty_no_valid_soilgrids_support"


def test_audit_active_mask_excludes_ocean_missing_values():
    shape = (3, 1, 2)
    valid = np.array([[[1.0, np.nan]], [[1.0, np.nan]], [[1.0, np.nan]]])
    dataset = xr.Dataset(
        {
            "sand_percent": (("depth", "lat", "lon"), valid * 40),
            "silt_percent": (("depth", "lat", "lon"), valid * 40),
            "clay_percent": (("depth", "lat", "lon"), valid * 20),
            "porosity": (("depth", "lat", "lon"), valid * 0.45),
            "theta_fc": (("depth", "lat", "lon"), valid * 0.30),
            "theta_wp": (("depth", "lat", "lon"), valid * 0.10),
            "resid_moist": (("depth", "lat", "lon"), valid * 0.05),
            "Ksat": (("depth", "lat", "lon"), valid * 10),
            "Ksat_valid_fraction": (("depth", "lat", "lon"), valid),
            "Ksat_geometric": (("depth", "lat", "lon"), valid * 9),
            "Ksat_harmonic": (("depth", "lat", "lon"), valid * 8),
        }
    )
    audit = audit_5min_tile(dataset, active_mask=np.array([[True, False]]))
    assert audit["mask_scope"] == "vic_domain_active_cells"
    assert audit["active_cell_count"] == 1
    assert audit["target_value_count"] == 3
    assert audit["complete_for_tile"]
