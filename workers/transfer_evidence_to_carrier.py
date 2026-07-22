"""Transfer bounded, locally consistent point evidence onto a trusted carrier."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import warnings

import numpy as np
from scipy.spatial import cKDTree


def file_hash(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest().upper()


def normalize(vectors: np.ndarray) -> np.ndarray:
    lengths = np.linalg.norm(vectors, axis=-1, keepdims=True)
    return np.divide(vectors, lengths, out=np.zeros_like(vectors), where=lengths > 1e-12)


def patch_selection_mask(
    labels: np.ndarray | None,
    requested: list[int] | None,
    count: int,
) -> np.ndarray:
    if not requested:
        return np.ones(count, dtype=bool)
    if labels is None:
        raise ValueError("requested patch IDs require evidence patch_id")
    labels = np.asarray(labels)
    if labels.shape != (count,):
        raise ValueError("evidence patch_id must align with points")
    selected = np.isin(labels, np.asarray(requested, dtype=labels.dtype))
    if not selected.any():
        raise ValueError("requested patch IDs selected no evidence points")
    return selected


def feather_normal_offsets(
    offsets: np.ndarray,
    accepted: np.ndarray,
    edges: np.ndarray,
    *,
    rings: int,
    decay: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Extend accepted offsets over mesh rings with multiplicative decay."""

    if rings < 0 or not 0 < decay <= 1:
        raise ValueError("invalid feather settings")
    values = np.asarray(offsets, dtype=np.float64).copy()
    active = np.asarray(accepted, dtype=bool).copy()
    edges = np.asarray(edges, dtype=np.int64)
    for _ in range(rings):
        totals = np.zeros(len(values), dtype=np.float64)
        counts = np.zeros(len(values), dtype=np.int64)
        left_active = active[edges[:, 0]]
        right_active = active[edges[:, 1]]
        np.add.at(totals, edges[right_active, 0], values[edges[right_active, 1]])
        np.add.at(counts, edges[right_active, 0], 1)
        np.add.at(totals, edges[left_active, 1], values[edges[left_active, 0]])
        np.add.at(counts, edges[left_active, 1], 1)
        new_ring = (~active) & (counts > 0)
        if not new_ring.any():
            break
        values[new_ring] = decay * totals[new_ring] / counts[new_ring]
        active[new_ring] = True
    values[~active] = 0.0
    return values, active


def robust_normal_offsets(
    vertices: np.ndarray,
    normals: np.ndarray,
    evidence_points: np.ndarray,
    evidence_normals: np.ndarray,
    *,
    neighbors: int,
    maximum_match_distance: float,
    minimum_normal_dot: float,
    maximum_mad: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    if neighbors < 3 or maximum_match_distance <= 0 or maximum_mad <= 0:
        raise ValueError("invalid evidence-transfer settings")
    distances, indices = cKDTree(evidence_points).query(vertices, k=neighbors, workers=-1)
    points = evidence_points[indices]
    paired_normals = evidence_normals[indices]
    normal_agreement = np.abs(np.einsum("vki,vi->vk", paired_normals, normals))
    signed = np.einsum("vki,vi->vk", points - vertices[:, None, :], normals)
    valid = (distances <= maximum_match_distance) & (normal_agreement >= minimum_normal_dot)
    signed_masked = np.where(valid, signed, np.nan)
    # NumPy emits RuntimeWarning for rows with no accepted neighbours even
    # though those rows are rejected immediately below. Keep that expected
    # condition quiet while preserving NaN as the rejection sentinel.
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="All-NaN slice encountered")
        offsets = np.nanmedian(signed_masked, axis=1)
        mad = np.nanmedian(np.abs(signed_masked - offsets[:, None]), axis=1)
    support = valid.sum(axis=1)
    accepted = (
        (support >= max(3, neighbors // 2))
        & np.isfinite(offsets)
        & np.isfinite(mad)
        & (mad <= maximum_mad)
    )
    offsets[~accepted] = 0.0
    return offsets, accepted, support, mad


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
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--neighbors", type=int, default=8)
    parser.add_argument("--maximum-match-distance", type=float, default=0.006)
    parser.add_argument("--minimum-normal-dot", type=float, default=0.70)
    parser.add_argument("--maximum-mad", type=float, default=0.0015)
    parser.add_argument("--maximum-displacement", type=float, default=0.0015)
    parser.add_argument("--smoothing-iterations", type=int, default=2)
    parser.add_argument("--smoothing-weight", type=float, default=0.25)
    parser.add_argument("--patch-id", type=int, action="append")
    parser.add_argument("--feather-rings", type=int, default=0)
    parser.add_argument("--feather-decay", type=float, default=0.5)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"immutable output already exists: {args.output}")
    if (
        args.maximum_displacement <= 0
        or args.smoothing_iterations < 0
        or args.feather_rings < 0
        or not 0 < args.feather_decay <= 1
    ):
        raise ValueError("invalid displacement or smoothing setting")

    import trimesh

    carrier_path, evidence_path = args.carrier.resolve(), args.evidence.resolve()
    carrier = trimesh.load(carrier_path, force="mesh", process=True)
    if not carrier.is_watertight or not carrier.is_winding_consistent:
        raise RuntimeError("carrier failed topology gate")
    before = metrics(carrier)
    with np.load(evidence_path) as payload:
        evidence_points = np.asarray(payload["points"], dtype=np.float64)
        evidence_normals = normalize(np.asarray(payload["normals"], dtype=np.float64))
        patch_ids = np.asarray(payload["patch_id"]) if "patch_id" in payload else None
    evidence_selected = patch_selection_mask(
        patch_ids,
        args.patch_id,
        len(evidence_points),
    )
    evidence_points = evidence_points[evidence_selected]
    evidence_normals = evidence_normals[evidence_selected]
    if len(evidence_points) < args.neighbors:
        raise RuntimeError("selected evidence has fewer points than neighbors")
    vertices = np.asarray(carrier.vertices, dtype=np.float64)
    normals = normalize(np.asarray(carrier.vertex_normals, dtype=np.float64))
    offsets, accepted, support, mad = robust_normal_offsets(
        vertices,
        normals,
        evidence_points,
        evidence_normals,
        neighbors=args.neighbors,
        maximum_match_distance=args.maximum_match_distance,
        minimum_normal_dot=args.minimum_normal_dot,
        maximum_mad=args.maximum_mad,
    )
    offsets = np.clip(offsets, -args.maximum_displacement, args.maximum_displacement)
    edges = np.asarray(carrier.edges_unique, dtype=np.int64)
    offsets, movable = feather_normal_offsets(
        offsets,
        accepted,
        edges,
        rings=args.feather_rings,
        decay=args.feather_decay,
    )
    for _ in range(args.smoothing_iterations):
        totals = np.zeros(len(offsets), dtype=np.float64)
        counts = np.zeros(len(offsets), dtype=np.float64)
        np.add.at(totals, edges[:, 0], offsets[edges[:, 1]])
        np.add.at(totals, edges[:, 1], offsets[edges[:, 0]])
        np.add.at(counts, edges[:, 0], 1)
        np.add.at(counts, edges[:, 1], 1)
        means = np.divide(totals, counts, out=np.zeros_like(totals), where=counts > 0)
        offsets[movable] = (
            (1.0 - args.smoothing_weight) * offsets[movable]
            + args.smoothing_weight * means[movable]
        )
        offsets[~movable] = 0.0
    carrier.vertices = vertices + normals * offsets[:, None]
    if not carrier.is_watertight or not carrier.is_winding_consistent:
        raise RuntimeError("evidence transfer broke the carrier topology gate")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    carrier.export(args.output)
    reloaded = trimesh.load(args.output, force="mesh", process=True)
    if not reloaded.is_watertight or not reloaded.is_winding_consistent:
        args.output.unlink(missing_ok=True)
        raise RuntimeError("reloaded evidence-transfer mesh failed topology gate")
    values = np.abs(offsets[accepted])
    report = {
        "schema_version": 1,
        "stage": "bounded_point_evidence_transfer",
        "status": "succeeded",
        "colmap_used": False,
        "inputs": {
            "carrier": str(carrier_path),
            "carrier_sha256": file_hash(carrier_path),
            "evidence": str(evidence_path),
            "evidence_sha256": file_hash(evidence_path),
        },
        "settings": vars(args) | {"carrier": str(carrier_path), "evidence": str(evidence_path), "output": str(args.output.resolve())},
        "mapping": {
            "evidence_points": int(len(evidence_points)),
            "explicit_patch_ids": args.patch_id,
            "accepted_vertices": int(accepted.sum()),
            "moved_vertices": int(movable.sum()),
            "accepted_fraction": float(accepted.mean()),
            "support_p50": float(np.median(support[accepted])) if accepted.any() else 0.0,
            "mad_p95": float(np.quantile(mad[accepted], 0.95)) if accepted.any() else 0.0,
            "displacement_abs_p50": float(np.median(values)) if len(values) else 0.0,
            "displacement_abs_p95": float(np.quantile(values, 0.95)) if len(values) else 0.0,
            "displacement_abs_max": float(values.max()) if len(values) else 0.0,
        },
        "before": before,
        "after": metrics(carrier),
        "final_reload": metrics(reloaded),
        "artifacts": {"native_mesh": str(args.output.resolve())},
    }
    args.output.with_suffix(".json").write_text(
        json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
