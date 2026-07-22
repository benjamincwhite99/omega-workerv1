from __future__ import annotations

import numpy as np

from workers.screened_surface_guidance import solve_screened_offsets


def test_screened_offsets_are_smooth_and_screened() -> None:
    solution, iterations = solve_screened_offsets(
        np.array([1.0, -1.0, 1.0, -1.0]),
        np.array([[0, 1], [1, 2], [2, 3]]),
        np.ones(4),
        data_weight=1.0,
        smoothness_weight=20.0,
        magnitude_weight=0.25,
    )
    assert iterations > 0
    assert np.max(np.abs(np.diff(solution))) < 0.2
    assert np.max(np.abs(solution)) < 1.0


def test_screened_offsets_diffuse_into_unsupported_vertex() -> None:
    solution, _ = solve_screened_offsets(
        np.array([1.0, 0.0, 0.0]),
        np.array([[0, 1], [1, 2]]),
        np.array([1.0, 0.0, 0.0]),
        data_weight=1.0,
        smoothness_weight=2.0,
        magnitude_weight=0.25,
    )
    assert 0 < solution[1] < solution[0]
    assert 0 < solution[2] < solution[1]


def test_screened_offsets_reject_invalid_weights() -> None:
    try:
        solve_screened_offsets(
            np.zeros(2),
            np.array([[0, 1]]),
            np.ones(2),
            data_weight=1.0,
            smoothness_weight=-1.0,
            magnitude_weight=0.25,
        )
    except ValueError:
        return
    raise AssertionError("negative smoothness weight was accepted")
