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
