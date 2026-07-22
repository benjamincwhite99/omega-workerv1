"""Apply smooth, screened normal guidance from a proposal surface to a carrier.

The proposal supplies only a low-frequency geometric target. The trusted
carrier supplies topology and all output faces. No camera reconstruction,
COLMAP artifact, or Pi3X artifact is read by this stage.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np


def file_hash(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest().upper()


def solve_screened_offsets(
    targets: np.ndarray,
    edges: np.ndarray,
    confidence: np.ndarray,
    *,
    data_weight: float,
    smoothness_weight: float,
    magnitude_weight: float,
    relative_tolerance: float = 1e-7,
    maximum_iterations: int = 1000,
) -> tuple[np.ndarray, int]:
    """Solve a screened graph-Laplacian scalar displacement field."""
    from scipy import sparse
    from scipy.sparse.linalg import cg

    targets = np.asarray(targets, dtype=np.float64)
    confidence = np.asarray(confidence, dtype=np.float64)
    edges = np.asarray(edges, dtype=np.int64)
    if targets.ndim != 1 or confidence.shape != targets.shape:
        raise ValueError("targets and confidence must be equal-length vectors")
    if edges.ndim != 2 or edges.shape[1] != 2:
        raise ValueError("edges must have shape (n, 2)")
    if (
        data_weight <= 0
        or smoothness_weight < 0
        or magnitude_weight <= 0
        or relative_tolerance <= 0
        or maximum_iterations < 1
        or np.any(confidence < 0)
        or not np.all(np.isfinite(targets))
        or not np.all(np.isfinite(confidence))
    ):
        raise ValueError("invalid screened-solver settings")

    count = len(targets)
    row = np.concatenate((edges[:, 0], edges[:, 1]))
    col = np.concatenate((edges[:, 1], edges[:, 0]))
    adjacency = sparse.coo_matrix(
        (np.ones(len(row), dtype=np.float64), (row, col)), shape=(count, count)
    ).tocsr()
    degree = np.asarray(adjacency.sum(axis=1)).ravel()
    mean_degree = max(float(degree.mean()), 1.0)
    laplacian = sparse.diags(degree) - adjacency
    diagonal = data_weight * confidence + magnitude_weight
    system = sparse.diags(diagonal) + (smoothness_weight / mean_degree) * laplacian
    rhs = data_weight * confidence * targets
    iterations = 0

    def count_iteration(_solution: np.ndarray) -> None:
        nonlocal iterations
        iterations += 1

    solution, info = cg(
        system,
        rhs,
        rtol=relative_tolerance,
        atol=0.0,
        maxiter=maximum_iterations,
        callback=count_iteration,
    )
    if info != 0 or not np.all(np.isfinite(solution)):
        raise RuntimeError(f"screened displacement solve failed: cg_info={info}")
    return np.asarray(solution), iterations


def mesh_metrics(mesh) -> dict[str, object]:
    return {
        "vertices": int(len(mesh.vertices)),
        "triangles": int(len(mesh.faces)),
        "components": int(mesh.body_count),
        "watertight": bool(mesh.is_watertight),
        "winding_consistent": bool(mesh.is_winding_consistent),
        "area": float(mesh.area),
        "volume": float(mesh.volume),
        "extents": [float(value) for value in mesh.extents],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--carrier", type=Path, required=True)
    parser.add_argument("--guide-surface", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--maximum-match-distance", type=float, default=0.02)
    parser.add_argument("--minimum-normal-dot", type=float, default=0.5)
    parser.add_argument("--maximum-displacement", type=float, default=0.002)
    parser.add_argument("--data-weight", type=float, default=1.0)
    parser.add_argument("--smoothness-weight", type=float, default=20.0)
    parser.add_argument("--magnitude-weight", type=float, default=0.25)
    parser.add_argument("--relative-tolerance", type=float, default=1e-7)
    parser.add_argument("--maximum-iterations", type=int, default=1000)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"immutable output already exists: {args.output}")
    if (
        args.maximum_match_distance <= 0
        or args.maximum_displacement <= 0
        or not 0 <= args.minimum_normal_dot <= 1
    ):
        raise ValueError("invalid mapping settings")

    import open3d as o3d
    import trimesh

    carrier_path = args.carrier.resolve()
    guide_path = args.guide_surface.resolve()
    carrier = trimesh.load(carrier_path, force="mesh", process=True)
    guide = trimesh.load(guide_path, force="mesh", process=True)
    before = mesh_metrics(carrier)
    if not carrier.is_watertight or not carrier.is_winding_consistent:
        raise RuntimeError("carrier failed topology gate")

    guide_legacy = o3d.geometry.TriangleMesh(
        o3d.utility.Vector3dVector(np.asarray(guide.vertices)),
        o3d.utility.Vector3iVector(np.asarray(guide.faces)),
    )
    scene = o3d.t.geometry.RaycastingScene()
    scene.add_triangles(o3d.t.geometry.TriangleMesh.from_legacy(guide_legacy))
    carrier_vertices = np.asarray(carrier.vertices, dtype=np.float64)
    result = scene.compute_closest_points(
        o3d.core.Tensor(carrier_vertices.astype(np.float32))
    )
    closest = result["points"].numpy().astype(np.float64)
    primitive_ids = result["primitive_ids"].numpy().astype(np.int64)

    triangles = np.asarray(guide.triangles, dtype=np.float64)
    guide_normals = np.cross(
        triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]
    )
    lengths = np.linalg.norm(guide_normals, axis=1)
    guide_normals = np.divide(
        guide_normals,
        lengths[:, None],
        out=np.zeros_like(guide_normals),
        where=lengths[:, None] > 1e-12,
    )
    carrier_normals = np.asarray(carrier.vertex_normals, dtype=np.float64)
    displacement = closest - carrier_vertices
    distance = np.linalg.norm(displacement, axis=1)
    normal_dot = np.abs(
        np.einsum("ij,ij->i", carrier_normals, guide_normals[primitive_ids])
    )
    supported = (
        np.isfinite(distance)
        & (distance <= args.maximum_match_distance)
        & (normal_dot >= args.minimum_normal_dot)
    )
    confidence = np.zeros(len(carrier_vertices), dtype=np.float64)
    distance_taper = np.clip(1.0 - distance / args.maximum_match_distance, 0.0, 1.0)
    confidence[supported] = (
        distance_taper[supported]
        * (normal_dot[supported] - args.minimum_normal_dot)
        / max(1.0 - args.minimum_normal_dot, 1e-12)
    )
    target = np.zeros(len(carrier_vertices), dtype=np.float64)
    target[supported] = np.einsum(
        "ij,ij->i", displacement[supported], carrier_normals[supported]
    )
    target = np.clip(target, -args.maximum_displacement, args.maximum_displacement)
    offsets, cg_iterations = solve_screened_offsets(
        target,
        np.asarray(carrier.edges_unique),
        confidence,
        data_weight=args.data_weight,
        smoothness_weight=args.smoothness_weight,
        magnitude_weight=args.magnitude_weight,
        relative_tolerance=args.relative_tolerance,
        maximum_iterations=args.maximum_iterations,
    )
    offsets = np.clip(offsets, -args.maximum_displacement, args.maximum_displacement)
    carrier.vertices = carrier_vertices + carrier_normals * offsets[:, None]
    after = mesh_metrics(carrier)
    if not carrier.is_watertight or not carrier.is_winding_consistent:
        raise RuntimeError("screened guidance unexpectedly broke topology")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    file_type = args.output.suffix.lstrip(".").lower()
    carrier.export(temporary, file_type=file_type)
    temporary.replace(args.output)
    reloaded = trimesh.load(args.output, force="mesh", process=True)
    final = mesh_metrics(reloaded)
    if not reloaded.is_watertight or not reloaded.is_winding_consistent:
        args.output.unlink(missing_ok=True)
        raise RuntimeError("reloaded screened result failed topology gate")

    abs_supported = np.abs(offsets[supported])
    report = {
        "schema_version": 1,
        "stage": "screened_surface_guidance",
        "status": "succeeded",
        "colmap_used": False,
        "pi3x_used": False,
        "inputs": {
            "carrier": str(carrier_path),
            "carrier_sha256": file_hash(carrier_path),
            "guide_surface": str(guide_path),
            "guide_surface_sha256": file_hash(guide_path),
        },
        "settings": vars(args) | {
            "carrier": str(args.carrier),
            "guide_surface": str(args.guide_surface),
            "output": str(args.output),
        },
        "mapping": {
            "supported_vertex_fraction": float(supported.mean()),
            "confidence_mean_supported": float(confidence[supported].mean()),
            "match_distance_p50": float(np.median(distance[supported])),
            "match_distance_p95": float(np.quantile(distance[supported], 0.95)),
            "target_abs_p95": float(np.quantile(np.abs(target[supported]), 0.95)),
            "offset_abs_p50": float(np.median(abs_supported)),
            "offset_abs_p95": float(np.quantile(abs_supported, 0.95)),
            "offset_abs_max": float(abs_supported.max()),
            "cg_iterations": cg_iterations,
        },
        "before": before,
        "after": after,
        "final_reload": final,
        "artifacts": {"output": str(args.output.resolve())},
    }
    args.output.with_suffix(".json").write_text(
        json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
