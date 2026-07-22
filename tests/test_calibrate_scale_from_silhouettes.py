from __future__ import annotations

import numpy as np
import pytest

from workers.calibrate_scale_from_silhouettes import (
    choose_scale,
    mask_iou,
    scale_vertices_for_mode,
)


def test_mask_iou_counts_overlap_and_union() -> None:
    rendered = np.array([[True, True], [False, False]])
    target = np.array([[True, False], [True, False]])
    assert mask_iou(rendered, target) == pytest.approx(1 / 3)


def test_choose_scale_uses_selection_split_only() -> None:
    rows = [
        {"scale": 0.97, "split": "selection", "iou": 0.9},
        {"scale": 1.00, "split": "selection", "iou": 0.8},
        {"scale": 0.97, "split": "held_out", "iou": 0.1},
        {"scale": 1.00, "split": "held_out", "iou": 0.99},
    ]
    assert choose_scale(rows) == pytest.approx(0.97)


def test_choose_scale_tie_prefers_identity() -> None:
    rows = [
        {"scale": 0.98, "split": "selection", "iou": 0.8},
        {"scale": 1.00, "split": "selection", "iou": 0.8},
    ]
    assert choose_scale(rows) == pytest.approx(1.0)


def test_principal_axis_scale_changes_only_axis_projection() -> None:
    vertices = np.array([[2.0, 3.0, 4.0]])
    scaled = scale_vertices_for_mode(
        vertices,
        0.5,
        mode="principal_axis",
        origin=np.array([1.0, 1.0, 1.0]),
        principal_axis=np.array([1.0, 0.0, 0.0]),
    )
    np.testing.assert_allclose(scaled, [[1.5, 3.0, 4.0]])
