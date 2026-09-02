from pathlib import Path

import netCDF4
import numpy as np
import pytest

from vic_parameter.bundle import VariableSource, assemble_parameter_bundle


def write_bundle(path: Path, values: np.ndarray, *, lon=(10.0, 20.0)) -> None:
    with netCDF4.Dataset(path, "w") as dataset:
        dataset.createDimension("lat", 2)
        dataset.createDimension("lon", 2)
        dataset.createVariable("lat", "f8", ("lat",))[:] = [-0.5, 0.5]
        dataset.createVariable("lon", "f8", ("lon",))[:] = lon
        variable = dataset.createVariable(
            "elev", "f8", ("lat", "lon"), fill_value=-9999.0
        )
        variable.units = "m"
        variable[:] = values


def test_assembler_replaces_explicit_variable_and_preserves_template(tmp_path):
    template = tmp_path / "template.nc"
    source = tmp_path / "source.nc"
    output = tmp_path / "output.nc"
    write_bundle(template, np.ones((2, 2)))
    write_bundle(source, np.full((2, 2), 42.0))

    assemble_parameter_bundle(
        template,
        output,
        {"elev": VariableSource(source, "elev")},
        required_replacements={"elev"},
    )

    with netCDF4.Dataset(output) as dataset:
        np.testing.assert_allclose(dataset["elev"][:], 42)
        assert dataset["elev"].units == "m"
        assert dataset.explicit_replacements == "elev"
    with netCDF4.Dataset(template) as dataset:
        np.testing.assert_allclose(dataset["elev"][:], 1)


def test_assembler_rejects_coordinate_mismatch(tmp_path):
    template = tmp_path / "template.nc"
    source = tmp_path / "source.nc"
    write_bundle(template, np.ones((2, 2)))
    write_bundle(source, np.ones((2, 2)), lon=(11.0, 21.0))

    with pytest.raises(ValueError, match="coordinate mismatch"):
        assemble_parameter_bundle(
            template,
            tmp_path / "output.nc",
            {"elev": VariableSource(source, "elev")},
        )


def test_assembler_requires_declared_scientific_replacements(tmp_path):
    template = tmp_path / "template.nc"
    write_bundle(template, np.ones((2, 2)))
    with pytest.raises(ValueError, match="required replacement"):
        assemble_parameter_bundle(
            template,
            tmp_path / "output.nc",
            {},
            required_replacements={"elev", "Cv"},
        )


def test_assembler_refuses_existing_or_partial_output(tmp_path):
    template = tmp_path / "template.nc"
    write_bundle(template, np.ones((2, 2)))
    output = tmp_path / "output.nc"
    output.touch()
    with pytest.raises(FileExistsError):
        assemble_parameter_bundle(template, output, {})


def test_assembler_translates_source_mask_to_target_fill_value(tmp_path):
    template = tmp_path / "template.nc"
    source = tmp_path / "source.nc"
    output = tmp_path / "output.nc"
    write_bundle(template, np.ones((2, 2)))
    with netCDF4.Dataset(source, "w") as dataset:
        dataset.createDimension("lat", 2)
        dataset.createDimension("lon", 2)
        dataset.createVariable("lat", "f8", ("lat",))[:] = [-0.5, 0.5]
        dataset.createVariable("lon", "f8", ("lon",))[:] = [10.0, 20.0]
        variable = dataset.createVariable(
            "overstory", "i1", ("lat", "lon"), fill_value=-127
        )
        variable[:] = np.ma.array(
            [[1, 0], [0, 1]], mask=[[False, True], [False, False]]
        )

    assemble_parameter_bundle(
        template,
        output,
        {"elev": VariableSource(source, "overstory")},
        required_replacements={"elev"},
    )

    with netCDF4.Dataset(output) as dataset:
        actual = dataset["elev"][:]
        np.testing.assert_array_equal(np.ma.getmaskarray(actual), [[False, True], [False, False]])
        np.testing.assert_array_equal(actual.compressed(), [1.0, 0.0, 1.0])


def test_assembler_adopts_source_fill_when_template_has_none(tmp_path):
    template = tmp_path / "template.nc"
    source = tmp_path / "source.nc"
    output = tmp_path / "output.nc"
    with netCDF4.Dataset(template, "w") as dataset:
        dataset.createDimension("lat", 2)
        dataset.createDimension("lon", 2)
        dataset.createVariable("lat", "f8", ("lat",))[:] = [-0.5, 0.5]
        dataset.createVariable("lon", "f8", ("lon",))[:] = [10.0, 20.0]
        dataset.createVariable("Cv", "f8", ("lat", "lon"))[:] = 1.0
    with netCDF4.Dataset(source, "w") as dataset:
        dataset.createDimension("lat", 2)
        dataset.createDimension("lon", 2)
        dataset.createVariable("lat", "f8", ("lat",))[:] = [-0.5, 0.5]
        dataset.createVariable("lon", "f8", ("lon",))[:] = [10.0, 20.0]
        variable = dataset.createVariable(
            "Cv", "f4", ("lat", "lon"), fill_value=np.nan
        )
        variable[:] = np.ma.array(
            [[0.25, 0.5], [0.75, 1.0]], mask=[[False, True], [False, False]]
        )

    assemble_parameter_bundle(
        template,
        output,
        {"Cv": VariableSource(source, "Cv")},
        required_replacements={"Cv"},
    )

    with netCDF4.Dataset(output) as dataset:
        actual = dataset["Cv"][:]
        assert np.isnan(dataset["Cv"]._FillValue)
        np.testing.assert_array_equal(np.ma.getmaskarray(actual), [[False, True], [False, False]])
        np.testing.assert_allclose(actual.compressed(), [0.25, 0.75, 1.0])


def test_assembler_promotes_legacy_missing_value_to_fill_value(tmp_path):
    template = tmp_path / "template.nc"
    output = tmp_path / "output.nc"
    with netCDF4.Dataset(template, "w") as dataset:
        dataset.createDimension("lat", 2)
        variable = dataset.createVariable("avg_T", "f8", ("lat",))
        variable.missing_value = -9999.0
        variable.eulaVlliF_ = -9999.0
        variable[:] = [12.0, -9999.0]

    assemble_parameter_bundle(template, output, {})

    with netCDF4.Dataset(output) as dataset:
        variable = dataset["avg_T"]
        assert variable._FillValue == -9999.0
        assert variable.missing_value == -9999.0
        np.testing.assert_array_equal(np.ma.getmaskarray(variable[:]), [False, True])
