import pytest

from vic_parameter.veghist import month_day_indices, source_time_index


def test_month_day_indices_handle_leap_year():
    normal = month_day_indices(1979)
    leap = month_day_indices(1980)
    assert normal[-1][2] == 365
    assert leap[-1][2] == 366
    assert normal[1] == (1, 31, 59)
    assert leap[1] == (1, 31, 60)


def test_source_time_index_and_backcast():
    assert source_time_index(1979, 0) is None
    assert source_time_index(2002, 11) is None
    assert source_time_index(2003, 0) == 0
    assert source_time_index(2022, 11) == 239


def test_invalid_month_is_not_silently_supported():
    with pytest.raises(ValueError, match="0..11"):
        source_time_index(2003, 12)
