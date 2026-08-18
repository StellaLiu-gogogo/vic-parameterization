from pathlib import Path

import numpy as np
from netCDF4 import Dataset

from vic_parameter.human_impact.mirca import (
    MircaFile,
    aggregate_arrays,
    expand_calendar_months,
    inventory_year,
    subset_latitude,
)


def _write(path: Path, values: np.ndarray) -> None:
    with Dataset(path, "w") as dataset:
        dataset.createDimension("month", 12)
        dataset.createDimension("latitude", 1)
        dataset.createDimension("longitude", 2)
        dataset.createVariable("month", "i4", ("month",))[:] = np.arange(1, 13)
        dataset.createVariable("latitude", "f8", ("latitude",))[:] = [89.95833333333333]
        dataset.createVariable("longitude", "f8", ("longitude",))[:] = [
            -179.95833333333334,
            -179.875,
        ]
        dataset.createVariable("harvested_area", "f4", ("month", "latitude", "longitude"))[:] = values


def test_aggregate_uses_simultaneous_total_peak_and_rice_paddy(tmp_path):
    ir = np.zeros((12, 1, 2), dtype=np.float32)
    rf = np.zeros_like(ir)
    rice = np.zeros_like(ir)
    ir[0] = [4, 1]
    ir[1] = [1, 5]
    rf[0] = [3, 2]
    rf[1] = [5, 1]
    rice[0] = [2, 1]
    rice[1] = [1, 3]
    paths = [tmp_path / name for name in ("ir.nc", "rf.nc", "rice.nc")]
    for path, values in zip(paths, (ir, rf, rice), strict=True):
        _write(path, values)
    records = [
        MircaFile(paths[0], "Maize", 2000, "ir"),
        MircaFile(paths[1], "Maize", 2000, "rf"),
        MircaFile(paths[2], "Rice_1", 2000, "ir"),
    ]
    result = aggregate_arrays(records)
    np.testing.assert_array_equal(result["total_peak_month"], [[1, 2]])
    np.testing.assert_array_equal(result["max_simultaneous_total"], [[9, 9]])
    np.testing.assert_array_equal(result["ir_at_total_peak"], [[6, 8]])
    np.testing.assert_array_equal(result["rf_at_total_peak"], [[3, 1]])
    np.testing.assert_array_equal(result["paddy_at_total_peak"], [[2, 3]])


def test_subset_converts_north_to_south_source_into_vic_latitude_order():
    data = {
        "latitude": np.array([1.0, 0.0, -1.0]),
        "longitude": np.array([10.0]),
        "field": np.array([[1.0], [2.0], [3.0]]),
        "monthly": np.array([[[1.0], [2.0], [3.0]]]),
    }
    result = subset_latitude(data, -1.0, 1.0)
    np.testing.assert_array_equal(result["latitude"], [-1.0, 0.0, 1.0])
    np.testing.assert_array_equal(result["field"][:, 0], [3.0, 2.0, 1.0])
    np.testing.assert_array_equal(result["monthly"][0, :, 0], [3.0, 2.0, 1.0])


def test_expand_calendar_months_reorders_labels_and_restores_missing_zero():
    source = np.array([[[10.0]], [[30.0]], [[20.0]]], dtype=np.float32)
    result, missing = expand_calendar_months(source, np.array([1, 3, 2]))
    np.testing.assert_array_equal(result[:4, 0, 0], [10.0, 20.0, 30.0, 0.0])
    assert missing == (4, 5, 6, 7, 8, 9, 10, 11, 12)


def test_v2_rice_names_are_inventoried_and_aggregated_as_paddy(tmp_path):
    values = np.ones((12, 1, 2), dtype=np.float32)
    crops = ["Rice1", "Rice2", "Rice3"] + [f"Crop{index}" for index in range(26)]
    for system, selected in (("ir", crops), ("rf", crops[:-1])):
        for crop in selected:
            _write(tmp_path / f"MIRCA-OS_{crop}_2020_{system}.nc", values)
    records = inventory_year(tmp_path, 2020)
    result = aggregate_arrays(records)
    np.testing.assert_array_equal(result["monthly_paddy"], 3 * values)
