from __future__ import annotations

import numpy as np

from workers.transfer_surface_to_carrier import smooth_offsets


def test_smooth_offsets_respects_unsupported_vertices() -> None:
    edges = np.array([[0, 1], [1, 2]])
    values = smooth_offsets(
        np.array([1.0, 0.0, 0.0]),
        edges,
        np.array([True, True, False]),
        iterations=1,
        weight=1.0,
    )
    np.testing.assert_allclose(values, [0.0, 1.0, 0.0])


def test_smooth_offsets_rejects_invalid_weight() -> None:
    try:
        smooth_offsets(
            np.zeros(2),
            np.array([[0, 1]]),
            np.ones(2, dtype=bool),
            iterations=1,
            weight=1.1,
        )
    except ValueError:
        return
    raise AssertionError("invalid weight was accepted")
