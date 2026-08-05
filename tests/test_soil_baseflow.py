import numpy as np
import pytest
import xarray as xr

from vic_parameter.soil.baseflow import (
    BaseflowOption,
    EXPECTED_NIJSSEN_SEMANTICS,
    nijssen_to_internal_arno,
    read_image_global_baseflow,
    validate_baseflow_semantics,
)


def _dataset(**attrs):
    return xr.Dataset(
        {
            "Ds": ("cell", [0.02, 0.03]),
            "Dsmax": ("cell", [0.001, 0.002]),
            "Ws": ("cell", [100.0, 120.0]),
            "c": ("cell", [2.0, 2.0]),
        },
        attrs=attrs,
    )


def test_global_parameter_parser_ignores_comments(tmp_path):
    path = tmp_path / "global.txt"
    path.write_text("# BASEFLOW ARNO\nBASEFLOW NIJSSEN2001 # active\n")
    assert read_image_global_baseflow(path) is BaseflowOption.NIJSSEN2001


def test_global_parameter_parser_allows_duplicate_identical_entries(tmp_path):
    path = tmp_path / "global.txt"
    path.write_text("BASEFLOW NIJSSEN2001\nBASEFLOW NIJSSEN2001\n")
    assert read_image_global_baseflow(path) is BaseflowOption.NIJSSEN2001


def test_global_parameter_parser_rejects_conflicting_entries(tmp_path):
    path = tmp_path / "global.txt"
    path.write_text("BASEFLOW ARNO\nBASEFLOW NIJSSEN2001\n")
    with pytest.raises(ValueError, match="Conflicting"):
        read_image_global_baseflow(path)


def test_semantic_checker_requires_explicit_metadata():
    audit = validate_baseflow_semantics(_dataset(), BaseflowOption.NIJSSEN2001)
    assert not audit.ok
    assert any("vic_baseflow_option" in error for error in audit.errors)


def test_semantic_checker_accepts_explicit_nijssen_mapping():
    audit = validate_baseflow_semantics(
        _dataset(
            vic_baseflow_option="NIJSSEN2001",
            baseflow_parameter_semantics=EXPECTED_NIJSSEN_SEMANTICS,
        ),
        BaseflowOption.NIJSSEN2001,
    )
    assert audit.ok


def test_nijssen_conversion_matches_source_equations():
    result = nijssen_to_internal_arno(0.02, 0.001, 100.0, 2.0, 400.0)
    expected_dsmax = 0.001 * 300.0**2 + 0.02 * 400.0
    assert result["Dsmax"] == pytest.approx(expected_dsmax)
    assert result["Ds"] == pytest.approx(0.02 * 100.0 / expected_dsmax)
    assert result["Ws"] == pytest.approx(0.25)


def test_nijssen_conversion_rejects_d3_above_capacity():
    with pytest.raises(ValueError, match="D3"):
        nijssen_to_internal_arno(0.02, 0.001, 500.0, 2.0, 400.0)
