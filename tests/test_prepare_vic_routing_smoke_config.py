import pytest
from pathlib import Path

import tools.prepare_vic_routing_smoke_config as module
from tools.prepare_vic_routing_smoke_config import replace_setting, setting_value


def test_replace_setting_changes_only_active_exact_key():
    lines = [
        "# RESULT_DIR /old/comment\n",
        "RESULT_DIR /old/result\n",
        "OUTFILE old\n",
    ]
    replace_setting(lines, "RESULT_DIR", "/new/result")
    assert lines == [
        "# RESULT_DIR /old/comment\n",
        "RESULT_DIR              /new/result\n",
        "OUTFILE old\n",
    ]


def test_replace_setting_rejects_duplicate_active_keys():
    lines = ["RESULT_DIR /one\n", "RESULT_DIR /two\n"]
    with pytest.raises(ValueError, match="found 2"):
        replace_setting(lines, "RESULT_DIR", "/new")


def test_setting_value_ignores_comment():
    assert setting_value(["# DOMAIN /wrong\n", "DOMAIN /right\n"], "DOMAIN") == "/right"


def test_replace_setting_supports_multi_token_value():
    lines = ["AGGFREQ NMONTHS 1\n"]
    replace_setting(lines, "AGGFREQ", "NDAYS 1")
    assert setting_value(lines, "AGGFREQ") == "NDAYS"
    assert lines == ["AGGFREQ                 NDAYS 1\n"]


def test_file_decomposition_options_are_declared():
    source = Path(module.__file__).read_text(encoding="utf-8")
    assert 'choices=("RANDOM", "BASIN", "FILE")' in source
    assert 'DECOMPOSITION_PARAMETERS {args.decomposition_parameters.resolve()}' in source
