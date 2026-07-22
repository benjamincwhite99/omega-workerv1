from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np


SCRIPT = Path(__file__).parents[1] / "workers" / "compare_surface.py"
SPEC = importlib.util.spec_from_file_location("compare_surface", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_scale_principal_axis_changes_only_dominant_axis() -> None:
    vertices = np.array(
        [[-2.0, 0.0, 0.0], [2.0, 0.0, 0.0], [0.0, -0.5, 0.0], [0.0, 0.5, 0.0]]
    )
    scaled = MODULE._scale_principal_axis(vertices, 0.5)
    np.testing.assert_allclose(scaled[:, 0], vertices[:, 0] * 0.5)
    np.testing.assert_allclose(scaled[:, 1:], vertices[:, 1:])
