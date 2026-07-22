"""Transfer low-frequency geometry from a measured surface to a trusted carrier."""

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


def smooth_offsets(
    offsets: np.ndarray,
    edges: np.ndarray,
    supported: np.ndarray,
    *,
    iterations: int,
    weight: float,
) -> np.ndarray:
    values = np.asarray(offsets, dtype=np.float64).copy()
    edges = np.asarray(edges, dtype=np.int64)
    supported = np.asarray(supported, dtype=bool)
    if iterations < 0 or not 0 <= weight <= 1:
        raise ValueError("invalid smoothing settings")
    for _ in range(iterations):
        totals = np.zeros_like(values)
        counts = np.zeros_like(values)
        np.add.at(totals, edges[:, 0], values[edges[:, 1]])
        np.add.at(totals, edges[:, 1], values[edges[:, 0]])
        np.add.at(counts, edges[:, 0], supported[edges[:, 1]])
        np.add.at(counts, edges[:, 1], supported[edges[:, 0]])
        means = np.divide(totals, counts, out=values.copy(), where=counts > 0)
        values[supported] = (1 - weight) * values[supported] + weight * means[supported]
        values[~supported] = 0.0
    return values


def metrics(mesh) -> dict[str, object]:
    return {
        "vertices": int(len(mesh.vertices)),
        "triangles": int(len(mesh.faces)),
        "components": int(mesh.body_count),
        "watertight": bool(mesh.is_watertight),
        "winding_consistent": bool(mesh.is_winding_consistent),
        "area": float(mesh.area),
        "volume": float(mesh.volume),
        "extents": mesh.extents.tolist(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--carrier", type=Path, required=True)
    parser.add_argument("--source-surface", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--maximum-match-distance", type=float, default=0.02)
    parser.add_argument("--minimum-normal-dot", type=float, default=0.5)
    parser.add_argument("--maximum-displacement", type=float, default=0.01)
    parser.add_argument("--smoothing-iterations", type=int, default=30)
    parser.add_argument("--smoothing-weight", type=float, default=0.5)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"immutable output already exists: {args.output}")
    if args.maximum_match_distance <= 0 or args.maximum_displacement <= 0:
        raise ValueError("distance caps must be positive")

    import open3d as o3d
    import trimesh

    carrier_path = args.carrier.resolve()
    source_path = args.source_surface.resolve()
    carrier = trimesh.load(carrier_path, force="mesh", process=True)
    source = trimesh.load(source_path, force="mesh", process=True)
    before = metrics(carrier)
    if not carrier.is_watertight or not carrier.is_winding_consistent:
        raise RuntimeError("carrier failed topology gate")

    source_legacy = o3d.geometry.TriangleMesh(
        o3d.utility.Vector3dVector(np.asarray(source.vertices)),
        o3d.utility.Vector3iVector(np.asarray(source.faces)),
    )
    source_tensor = o3d.t.geometry.TriangleMesh.from_legacy(source_legacy)
    scene = o3d.t.geometry.RaycastingScene()
    scene.add_triangles(source_tensor)
    query = o3d.core.Tensor(np.asarray(carrier.vertices, dtype=np.float32))
    closest = scene.compute_closest_points(query)
    closest_points = closest["points"].numpy().astype(np.float64)
    primitive_ids = closest["primitive_ids"].numpy().astype(np.int64)
    source_triangles = np.asarray(source.triangles, dtype=np.float64)
    source_face_normals = np.cross(
        source_triangles[:, 1] - source_triangles[:, 0],
        source_triangles[:, 2] - source_triangles[:, 0],
    )
    source_lengths = np.linalg.norm(source_face_normals, axis=1)
    source_face_normals = np.divide(
        source_face_normals,
        source_lengths[:, None],
        out=np.zeros_like(source_face_normals),
        where=source_lengths[:, None] > 1e-12,
    )
    carrier_normals = np.asarray(carrier.vertex_normals, dtype=np.float64)
    displacement = closest_points - np.asarray(carrier.vertices, dtype=np.float64)
    distance = np.linalg.norm(displacement, axis=1)
    normal_dot = np.abs(
        np.einsum("ij,ij->i", carrier_normals, source_face_normals[primitive_ids])
    )
    supported = (
        np.isfinite(distance)
        & (distance <= args.maximum_match_distance)
        & (normal_dot >= args.minimum_normal_dot)
    )
    raw_offsets = np.zeros(len(carrier.vertices), dtype=np.float64)
    raw_offsets[supported] = np.einsum(
        "ij,ij->i", displacement[supported], carrier_normals[supported]
    )
    raw_offsets = np.clip(
        raw_offsets, -args.maximum_displacement, args.maximum_displacement
    )
    offsets = smooth_offsets(
        raw_offsets,
        np.asarray(carrier.edges_unique),
        supported,
        iterations=args.smoothing_iterations,
        weight=args.smoothing_weight,
    )
    carrier.vertices = np.asarray(carrier.vertices) + carrier_normals * offsets[:, None]
    after = metrics(carrier)
    if not carrier.is_watertight or not carrier.is_winding_consistent:
        raise RuntimeError("surface transfer unexpectedly broke topology")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    carrier.export(temporary, file_type="stl")
    temporary.replace(args.output)
    reloaded = trimesh.load(args.output, force="mesh", process=True)
    final = metrics(reloaded)
    if not reloaded.is_watertight or not reloaded.is_winding_consistent:
        args.output.unlink(missing_ok=True)
        raise RuntimeError("reloaded transfer failed topology gate")
    supported_values = np.abs(offsets[supported])
    report = {
        "schema_version": 1,
        "stage": "transfer_low_frequency_surface_to_carrier",
        "status": "succeeded",
        "colmap_used": False,
        "inputs": {
            "carrier": str(carrier_path),
            "carrier_sha256": file_hash(carrier_path),
            "source_surface": str(source_path),
            "source_surface_sha256": file_hash(source_path),
        },
        "settings": {
            "maximum_match_distance": args.maximum_match_distance,
            "minimum_normal_dot": args.minimum_normal_dot,
            "maximum_displacement": args.maximum_displacement,
            "smoothing_iterations": args.smoothing_iterations,
            "smoothing_weight": args.smoothing_weight,
        },
        "mapping": {
            "supported_vertex_fraction": float(supported.mean()),
            "match_distance_p50": float(np.median(distance[supported])),
            "match_distance_p95": float(np.quantile(distance[supported], 0.95)),
            "raw_displacement_abs_p95": float(np.quantile(np.abs(raw_offsets[supported]), 0.95)),
            "smoothed_displacement_abs_p50": float(np.median(supported_values)),
            "smoothed_displacement_abs_p95": float(np.quantile(supported_values, 0.95)),
            "smoothed_displacement_abs_max": float(supported_values.max()),
        },
        "before": before,
        "after": after,
        "final_reload": final,
        "artifacts": {"output": str(args.output.resolve())},
    }
    args.output.with_suffix(".json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
