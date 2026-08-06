from pathlib import Path

from tools.build_albedo_cleanup_candidate import sha256, write_atomic


def test_sha256_and_atomic_refusal(tmp_path):
    source = tmp_path / "source"
    source.write_bytes(b"albedo")
    assert sha256(source) == "7b84cc4655a06af24c9bd8c38a241b021e79f4cd1bbebc22bf828d37aea20335"
    output = tmp_path / "report.json"
    write_atomic({"complete": True}, output)
    assert output.is_file()
    try:
        write_atomic({"complete": True}, output)
    except FileExistsError:
        pass
    else:
        raise AssertionError("overwrite was not refused")
