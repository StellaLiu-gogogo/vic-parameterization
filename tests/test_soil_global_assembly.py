from vic_parameter.soil.global_assembly import DIRECT_3D, PROVENANCE_3D, REPLACED_3D


def test_global_assembly_replaces_residual_moisture_from_tiles():
    assert "resid_moist" in DIRECT_3D
    assert "resid_moist" in REPLACED_3D
    assert DIRECT_3D.count("resid_moist") == 1


def test_global_assembly_uses_v10_provenance_schema():
    assert "bulk_density_source_flag" not in PROVENANCE_3D
    assert "bulk_density_valid_fraction" in PROVENANCE_3D
    assert "residual_moisture_source_flag" in PROVENANCE_3D
