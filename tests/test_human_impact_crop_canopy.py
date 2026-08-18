import numpy as np

from vic_parameter.human_impact.crop_canopy import (
    PROV_FORMAL_STATIC_SAME_CELL,
    PROV_GLOBAL_CROP,
    PROV_NEAREST_CROP_500KM,
    cell_area_km2,
    extend_crop_month,
)


def test_cell_area_decreases_toward_pole():
    area = cell_area_km2(np.array([0.0, 60.0]), np.array([0.0, 1.0]))
    assert area.shape == (2, 2)
    assert np.all(area > 0)
    assert area[0, 0] > area[1, 0]


def test_extend_crop_month_preserves_donor_and_uses_nearest():
    lat = np.array([0.0, 1.0])
    lon = np.array([0.0, 1.0])
    field = np.array([[0.2, np.nan], [np.nan, np.nan]], dtype="float32")
    target = np.ones((2, 2), dtype=bool)
    result, provenance, distance = extend_crop_month(field, target, lat, lon)
    assert result[0, 0] == np.float32(0.2)
    assert provenance[0, 0] == PROV_FORMAL_STATIC_SAME_CELL
    assert np.all(provenance[target & ~np.isfinite(field)] == PROV_NEAREST_CROP_500KM)
    assert np.isfinite(distance[1, 1])


def test_extend_crop_month_global_fallback_is_explicit():
    lat = np.array([-80.0, 80.0])
    lon = np.array([0.0, 180.0])
    field = np.array([[1.0, np.nan], [np.nan, np.nan]], dtype="float32")
    target = np.array([[True, False], [True, False]])
    result, provenance, _ = extend_crop_month(
        field, target, lat, lon, neighbor_limit_km=1.0, latitude_band_degrees=5.0
    )
    assert result[1, 0] == np.float32(1.0)
    assert provenance[1, 0] == PROV_GLOBAL_CROP
    assert np.isnan(result[1, 1])
