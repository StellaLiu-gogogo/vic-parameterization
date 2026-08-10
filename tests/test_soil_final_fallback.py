import numpy as np
import xarray as xr

from vic_parameter.soil.final_fallback import apply_historical_and_band_defaults


VARIABLES = (
    "cosby_b", "expt", "Ksat", "porosity", "phi_s", "theta_fc", "theta_wp",
    "bubble", "quartz", "bulk_density", "Wfc_FRACT", "Wpwp_FRACT", "Wcr_FRACT",
    "resid_moist",
)


def _dataset():
    shape = (3, 1, 2)
    data = {name: (("depth", "lat", "lon"), np.full(shape, np.nan)) for name in VARIABLES}
    data["soil_parameter_source_flag"] = (("depth", "lat", "lon"), np.full(shape, 4, dtype=np.uint8))
    data["soil_profile_source_flag"] = (("lat", "lon"), np.full((1, 2), 4, dtype=np.uint8))
    return xr.Dataset(data, coords={"depth": range(3), "lat": [10.0], "lon": [20.0, 21.0]})


def _rows():
    fields = [("lat", "f8"), ("lon", "f8")]
    for layer in range(1, 4):
        fields.extend((f"{name}[{layer}]", "f8") for name in (
            "N", "Ksat", "phi_s", "bubble", "quartz", "bulk_density",
            "soil_density", "Wcr", "Wp",
            "residual",
        ))
    rows = np.zeros(1, dtype=fields)
    rows["lat"], rows["lon"] = 10.1, 20.1
    for layer in range(1, 4):
        rows[f"N[{layer}]"] = 9.0 + layer
        rows[f"Ksat[{layer}]"] = 100.0 + layer
        rows[f"phi_s[{layer}]"] = -0.5
        rows[f"bubble[{layer}]"] = 10.0
        rows[f"quartz[{layer}]"] = 0.4
        rows[f"bulk_density[{layer}]"] = 1300.0
        rows[f"soil_density[{layer}]"] = 2650.0
        rows[f"Wcr[{layer}]"] = 0.4
        rows[f"Wp[{layer}]"] = 0.2
        rows[f"residual[{layer}]"] = 0.05
    return rows


def test_final_fallback_prefers_parent_then_uses_latitude_default():
    names = ("expt", "Ksat", "porosity", "phi_s", "bubble", "quartz", "bulk_density", "Wfc_FRACT", "Wpwp_FRACT", "Wcr_FRACT", "resid_moist")
    defaults = {"defaults": {band: {name: [float(i + 1)] * 3 for i, name in enumerate(names)} for band in ("tropical", "temperate", "high_latitude")}}
    output = apply_historical_and_band_defaults(_dataset(), _rows(), defaults)

    assert np.all(output.soil_parameter_source_flag[:, 0, 0] == 4)
    assert np.all(output.soil_parameter_source_flag[:, 0, 1] == 5)
    assert output.Ksat[0, 0, 0] == 101.0
    assert output.resid_moist[0, 0, 0] == defaults["defaults"]["tropical"]["resid_moist"][0]
    assert output.residual_moisture_source_flag[0, 0, 0] == 2
    assert output.Ksat[0, 0, 1] == defaults["defaults"]["tropical"]["Ksat"][0]
    assert np.isfinite(output[list(VARIABLES)].to_array()).all()
    assert output.attrs["nauta_mpr_fallback_used"] == "false"


def test_final_fallback_accepts_layered_profile_source_flag():
    dataset = _dataset().drop_vars("soil_profile_source_flag")
    dataset["soil_profile_source_flag"] = dataset["soil_parameter_source_flag"].copy()
    names = ("expt", "Ksat", "porosity", "phi_s", "bubble", "quartz", "bulk_density", "Wfc_FRACT", "Wpwp_FRACT", "Wcr_FRACT", "resid_moist")
    defaults = {"defaults": {band: {name: [1.0] * 3 for name in names} for band in ("tropical", "temperate", "high_latitude")}}
    output = apply_historical_and_band_defaults(dataset, _rows(), defaults)
    np.testing.assert_array_equal(
        output.soil_profile_source_flag, output.soil_parameter_source_flag
    )
