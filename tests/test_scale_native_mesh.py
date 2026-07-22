from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np


SCRIPT = Path(__file__).parents[1] / "workers" / "scale_native_mesh.py"
SPEC = importlib.util.spec_from_file_location("scale_native_mesh", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_scale_vertices_preserves_origin_and_scales_offsets() -> None:
    vertices = np.array([[1.0, 2.0, 3.0], [3.0, 2.0, 1.0]])
    origin = np.array([2.0, 2.0, 2.0])
    scaled = MODULE.scale_vertices(vertices, 0.5, origin=origin)
    np.testing.assert_allclose(scaled, [[1.5, 2.0, 2.5], [2.5, 2.0, 1.5]])


def test_scale_principal_axis_changes_only_long_direction() -> None:
    vertices = np.array(
        [[-2.0, -1.0, 0.0], [-2.0, 1.0, 0.0], [2.0, -1.0, 0.0], [2.0, 1.0, 0.0]]
    )
    scaled, origin, axis = MODULE.scale_principal_axis(vertices, 0.5)
    np.testing.assert_allclose(origin, [0.0, 0.0, 0.0], atol=1e-9)
    np.testing.assert_allclose(np.abs(axis), [1.0, 0.0, 0.0], atol=1e-9)
    np.testing.assert_allclose(np.ptp(scaled, axis=0), [2.0, 2.0, 0.0], atol=1e-9)
