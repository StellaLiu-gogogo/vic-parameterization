import numpy as np

from vic_parameter.modis.regrid import TargetWindow


def test_target_window_dimensions():
    window = TargetWindow(10, 20, 30, 50)
    assert window.width == 10
    assert window.height == 20
