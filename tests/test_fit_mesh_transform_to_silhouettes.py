from __future__ import annotations

import math

import numpy as np
import torch

from workers.fit_mesh_transform_to_silhouettes import rotation_matrix


def test_rotation_matrix_is_proper() -> None:
    matrix = rotation_matrix(torch.tensor([0.0, 0.0, math.pi / 2])).numpy()
    np.testing.assert_allclose(matrix.T @ matrix, np.eye(3), atol=1e-6)
    np.testing.assert_allclose(np.linalg.det(matrix), 1.0, atol=1e-6)
    np.testing.assert_allclose(matrix @ [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], atol=1e-6)
