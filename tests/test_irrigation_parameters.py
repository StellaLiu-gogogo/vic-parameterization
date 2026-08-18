"""Unit tests for the irrigation parameter contract, notably the efficiency convention."""

from __future__ import annotations

import numpy as np
import pytest
import xarray as xr

from vic_parameter.irrigation_parameters import (
    validate_dataset,
    validate_efficiency,
    validate_fraction,
)


class TestEfficiencyConvention:
    def test_values_inside_the_unit_interval_pass(self):
        r = validate_efficiency(np.array([0.23, 0.49, 0.72]))
        assert r["in_convention"]
        assert r["cells_above_one"] == 0

    def test_reciprocal_convention_is_rejected_and_diagnosed(self):
        """1.389-4.348 is the legacy/candidate range; it must not pass silently."""
        r = validate_efficiency(np.array([1.3889, 2.0588, 4.3478]))
        assert not r["in_convention"]
        assert r["cells_above_one"] == 3
        assert "reciprocal convention" in r["diagnosis"]

    def test_exactly_one_is_allowed(self):
        assert validate_efficiency(np.array([1.0]))["in_convention"]

    def test_zero_and_negative_are_rejected(self):
        assert not validate_efficiency(np.array([0.0, 0.5]))["in_convention"]
        assert not validate_efficiency(np.array([-0.1, 0.5]))["in_convention"]

    def test_fill_values_are_excluded(self):
        r = validate_efficiency(np.array([0.5, -1.0]), fill=-1.0)
        assert r["in_convention"]
        assert r["count"] == 1

    def test_a_single_bad_cell_fails_the_whole_field(self):
        values = np.full(1000, 0.5)
        values[123] = 2.06
        r = validate_efficiency(values)
        assert not r["in_convention"]
        assert r["cells_above_one"] == 1


class TestFraction:
    def test_unit_interval_passes(self):
        assert validate_fraction(np.array([0.0, 0.5, 1.0]))["in_range"]

    def test_out_of_range_is_counted(self):
        r = validate_fraction(np.array([-0.2, 0.5, 1.4]))
        assert not r["in_range"]
        assert r["outside_unit_interval"] == 2


def make_dataset(efficiency):
    return xr.Dataset(
        {
            "irrigation_efficiency": (("lat", "lon"), np.full((2, 2), efficiency)),
            "groundwater_fraction": (("lat", "lon"), np.full((2, 2), 0.3)),
            "veg_class": ("irr_class", np.array([14, 15])),
            "paddy": ("irr_class", np.array([0, 1])),
        },
        coords={"lat": [0.0, 1.0], "lon": [0.0, 1.0], "irr_class": [1, 2]},
    )


class TestDataset:
    def test_corrected_file_passes(self):
        result = validate_dataset(make_dataset(0.4857))
        assert result.passed, result.checks

    def test_reciprocal_file_fails_on_efficiency_only(self):
        result = validate_dataset(make_dataset(2.0588))
        assert not result.passed
        assert result.checks["efficiency_in_unit_interval"] is False
        assert result.checks["has_irrigation_efficiency"] is True
        assert result.checks["groundwater_fraction_in_range"] is True

    def test_missing_variable_is_reported(self):
        ds = make_dataset(0.5).drop_vars("paddy")
        result = validate_dataset(ds)
        assert not result.passed
        assert result.checks["has_paddy"] is False

    def test_missing_irr_class_dimension_is_reported(self):
        ds = xr.Dataset({"irrigation_efficiency": (("lat", "lon"), np.full((2, 2), 0.5))},
                        coords={"lat": [0.0, 1.0], "lon": [0.0, 1.0]})
        assert validate_dataset(ds).checks["has_irr_class_dimension"] is False

    def test_non_binary_paddy_is_rejected(self):
        ds = make_dataset(0.5)
        ds["paddy"] = ("irr_class", np.array([0, 2]))
        assert validate_dataset(ds).checks["paddy_is_binary"] is False
