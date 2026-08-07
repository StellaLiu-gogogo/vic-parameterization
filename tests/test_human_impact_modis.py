import numpy as np
import pytest

from vic_parameter.human_impact.modis import area_summary, extract_scenarios


def test_extracts_raw_classes_without_merging_mosaic():
    fractions = np.zeros((16, 1, 2), dtype=np.float32)
    fractions[12] = [0.2, 0.4]
    fractions[14] = [0.8, 0.2]
    result = extract_scenarios(fractions, np.arange(16))
    np.testing.assert_allclose(result["crop_raw12"], [[0.2, 0.4]])
    np.testing.assert_allclose(result["crop_raw14"], [[0.8, 0.2]])
    np.testing.assert_allclose(result["crop_raw12_plus_25pct_raw14"], [[0.4, 0.45]])
    np.testing.assert_allclose(result["crop_raw12_plus_50pct_raw14"], [[0.6, 0.5]])
    np.testing.assert_allclose(result["crop_raw12_plus_raw14"], [[1.0, 0.6]])


def test_area_summary_uses_active_domain_only():
    data = {
        "domain_mask": np.array([[1, 0]], dtype=np.int8),
        "cell_area": np.array([[10_000, 10_000]], dtype=np.float32),
        "crop_raw12": np.array([[0.5, 1.0]], dtype=np.float32),
        "crop_raw14": np.array([[0.2, 0.0]], dtype=np.float32),
    }
    for name, share in (("crop_raw12_plus_25pct_raw14", 0.25), ("crop_raw12_plus_50pct_raw14", 0.5), ("crop_raw12_plus_75pct_raw14", 0.75), ("crop_raw12_plus_raw14", 1.0)):
        data[name] = data["crop_raw12"] + share * data["crop_raw14"]
    summary = area_summary(data)
    assert summary["crop_raw12_area_ha"] == pytest.approx(0.5)
    assert summary["crop_raw14_area_ha"] == pytest.approx(0.2)
    assert summary["crop_raw12_plus_50pct_raw14_area_ha"] == pytest.approx(0.6)
