from pathlib import Path

import pytest
import rasterio

from tools.rasterize_routing_constraints_30s import (
    assert_reference_contract,
    classify_overlap_id_sets,
)


def test_real_hydrosheds_dir_acc_contract():
    root = Path("cache/routing/hydrosheds_v1_1")
    direction = root / "flow_direction/hyd_glo_dir_30s.tif"
    accumulation = root / "flow_accumulation/hyd_glo_acc_30s.tif"
    if not direction.exists() or not accumulation.exists():
        pytest.skip("HydroSHEDS cache is not present")
    report = assert_reference_contract(direction, accumulation)
    assert report["shape"] == [16800, 43200]
    assert report["crs"] == "EPSG:4326"
    assert report["bounds"] == pytest.approx([-180, -56, 180, 84])


def test_overlap_classification_distinguishes_self_overlap_from_ambiguity():
    ambiguous, unmatched = classify_overlap_id_sets(
        [{10}, {20, 30}, set(), {40}]
    )
    assert ambiguous == [1]
    assert unmatched == [2]
