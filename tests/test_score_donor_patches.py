from __future__ import annotations

import numpy as np

from workers.score_donor_patches import (
    connected_voxel_labels,
    grid_patch_labels,
    input_patch_labels,
    soft_agreement,
)


def test_connected_voxel_labels_separates_distant_regions() -> None:
    points = np.array(
        [[0.0, 0.0, 0.0], [0.09, 0.09, 0.09], [2.0, 0.0, 0.0], [2.09, 0.0, 0.0]]
    )
    labels = connected_voxel_labels(points, 0.1)
    assert labels[0] == labels[1]
    assert labels[2] == labels[3]
    assert labels[0] != labels[2]


def test_soft_agreement_rewards_close_aligned_points() -> None:
    scores = soft_agreement(
        np.array([0.0, 0.02]),
        np.array([0.0, 60.0]),
        distance_sigma=0.01,
        angle_sigma_degrees=30.0,
    )
    assert scores[0] == 1.0
    assert scores[0] > scores[1]


def test_grid_patch_labels_are_object_local() -> None:
    points = np.array([[10.0, 5.0, 2.0], [10.09, 5.0, 2.0], [10.11, 5.0, 2.0]])
    labels = grid_patch_labels(points, 0.1)
    assert labels[0] == labels[1]
    assert labels[1] != labels[2]


def test_input_patch_labels_preserve_existing_ids() -> None:
    labels = input_patch_labels(np.array([55, 55, 73], dtype=np.int64), 3)
    np.testing.assert_array_equal(labels, np.array([55, 55, 73], dtype=np.int32))
