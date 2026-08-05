import numpy as np

from vic_parameter.soil.usda_texture import classify_usda_membership, membership_labels


def test_usda_classifier_typical_classes():
    membership = classify_usda_membership(
        np.array([92.0, 82.0, 40.0, 8.0]),
        np.array([3.0, 6.0, 20.0, 5.0]),
    )
    labels = membership_labels(membership)
    assert labels.tolist() == ["sand", "loamy sand", "loam", "silt"]


def test_usda_classifier_retains_border_multiple_membership():
    membership = classify_usda_membership(52.0, 20.0)
    labels = membership_labels(membership)
    assert "/" in labels.item()


def test_usda_classifier_marks_invalid_as_unknown():
    labels = membership_labels(classify_usda_membership(np.nan, 10.0))
    assert labels.item() == "unknown texture"
