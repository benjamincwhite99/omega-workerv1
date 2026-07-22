from __future__ import annotations

import numpy as np

from workers.transfer_evidence_to_carrier import (
    feather_normal_offsets,
    patch_selection_mask,
    robust_normal_offsets,
)


def test_robust_normal_offsets_rejects_normal_outlier() -> None:
    vertices = np.array([[0.0, 0.0, 0.0]])
    normals = np.array([[0.0, 0.0, 1.0]])
    evidence = np.array(
        [[0.0, 0.0, 0.01], [0.001, 0.0, 0.01], [-0.001, 0.0, 0.01], [0.0, 0.0, 0.02]]
    )
    evidence_normals = np.array(
        [[0.0, 0.0, 1.0], [0.0, 0.0, 1.0], [0.0, 0.0, 1.0], [1.0, 0.0, 0.0]]
    )
    offsets, accepted, support, _ = robust_normal_offsets(
        vertices,
        normals,
        evidence,
        evidence_normals,
        neighbors=4,
        maximum_match_distance=0.03,
        minimum_normal_dot=0.8,
        maximum_mad=0.002,
    )
    assert accepted[0]
    assert support[0] == 3
    assert np.isclose(offsets[0], 0.01)


def test_patch_selection_mask_preserves_requested_identity() -> None:
    mask = patch_selection_mask(np.array([51, 52, 52, 55]), [52], 4)
    np.testing.assert_array_equal(mask, [False, True, True, False])


def test_feather_normal_offsets_tapers_across_mesh_rings() -> None:
    values, movable = feather_normal_offsets(
        np.array([1.0, 0.0, 0.0]),
        np.array([True, False, False]),
        np.array([[0, 1], [1, 2]]),
        rings=2,
        decay=0.5,
    )
    np.testing.assert_allclose(values, [1.0, 0.5, 0.25])
    np.testing.assert_array_equal(movable, [True, True, True])
