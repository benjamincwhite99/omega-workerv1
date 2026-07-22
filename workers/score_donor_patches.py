"""Score connected DA3 donor regions using softly aligned MapAnything evidence."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

try:
    from workers.filter_donor_consensus import align_similarity, camera_center, unit_rows
except ModuleNotFoundError:  # Direct ``python workers/...`` execution.
    from filter_donor_consensus import align_similarity, camera_center, unit_rows
from vggt_dsine_refiner.persisted_vggt import PersistedVggtRun


class DisjointSet:
    def __init__(self, count: int) -> None:
        self.parent = np.arange(count, dtype=np.int64)
        self.size = np.ones(count, dtype=np.int64)

    def find(self, value: int) -> int:
        while self.parent[value] != value:
            self.parent[value] = self.parent[self.parent[value]]
            value = int(self.parent[value])
        return value

    def union(self, left: int, right: int) -> None:
        left_root, right_root = self.find(left), self.find(right)
        if left_root == right_root:
            return
        if self.size[left_root] < self.size[right_root]:
            left_root, right_root = right_root, left_root
        self.parent[right_root] = left_root
        self.size[left_root] += self.size[right_root]


def connected_voxel_labels(points: np.ndarray, cell_size: float) -> np.ndarray:
    """Label points by 26-connected occupied voxels without a dense volume."""

    points = np.asarray(points, dtype=np.float64)
    if points.ndim != 2 or points.shape[1] != 3 or cell_size <= 0:
        raise ValueError("points must be Nx3 and cell_size must be positive")
    voxels, inverse = np.unique(
        np.floor(points / cell_size).astype(np.int64), axis=0, return_inverse=True
    )
    lookup = {tuple(voxel): index for index, voxel in enumerate(voxels)}
    sets = DisjointSet(len(voxels))
    earlier_offsets = [
        (dx, dy, dz)
        for dx in (-1, 0, 1)
        for dy in (-1, 0, 1)
        for dz in (-1, 0, 1)
        if (dx, dy, dz) < (0, 0, 0)
    ]
    for index, voxel in enumerate(voxels):
        for offset in earlier_offsets:
            neighbor = tuple(voxel + np.asarray(offset, dtype=np.int64))
            neighbor_index = lookup.get(neighbor)
            if neighbor_index is not None:
                sets.union(index, neighbor_index)
    roots = np.asarray([sets.find(index) for index in range(len(voxels))])
    _, compact = np.unique(roots, return_inverse=True)
    return compact[inverse].astype(np.int32)


def grid_patch_labels(points: np.ndarray, cell_size: float) -> np.ndarray:
    """Over-segment points into deterministic object-local spatial blocks."""

    points = np.asarray(points, dtype=np.float64)
    if points.ndim != 2 or points.shape[1] != 3 or cell_size <= 0:
        raise ValueError("points must be Nx3 and cell_size must be positive")
    origin = points.min(axis=0)
    cells = np.floor((points - origin) / cell_size).astype(np.int64)
    _, labels = np.unique(cells, axis=0, return_inverse=True)
    return labels.astype(np.int32)


def input_patch_labels(values: np.ndarray, count: int) -> np.ndarray:
    """Validate and preserve preselected patch identities."""

    labels = np.asarray(values)
    if labels.shape != (count,):
        raise ValueError("input patch_id must have one value per donor point")
    if not np.issubdtype(labels.dtype, np.integer):
        raise ValueError("input patch_id must be integer-valued")
    return labels.astype(np.int32, copy=False)


def soft_agreement(
    distances: np.ndarray,
    angles_degrees: np.ndarray,
    *,
    distance_sigma: float,
    angle_sigma_degrees: float,
) -> np.ndarray:
    if distance_sigma <= 0 or angle_sigma_degrees <= 0:
        raise ValueError("agreement sigmas must be positive")
    return np.exp(
        -0.5 * (np.asarray(distances) / distance_sigma) ** 2
        -0.5 * (np.asarray(angles_degrees) / angle_sigma_degrees) ** 2
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--vggt-envelope", type=Path, required=True)
    parser.add_argument("--agreement-observations-dir", type=Path, required=True)
    parser.add_argument("--agreement-points", type=Path, required=True)
    parser.add_argument("--donor-points", type=Path, required=True)
    parser.add_argument("--base-points", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--voxel-cell-fraction", type=float, default=0.004)
    parser.add_argument(
        "--patch-mode",
        choices=("connected", "grid", "input"),
        default="connected",
        help="relabel spatially or preserve donor_points patch_id identities",
    )
    parser.add_argument("--grid-patch-fraction", type=float, default=0.03)
    parser.add_argument("--distance-sigma-fraction", type=float, default=0.012)
    parser.add_argument("--angle-sigma-degrees", type=float, default=45.0)
    parser.add_argument("--minimum-patch-points", type=int, default=40)
    parser.add_argument("--minimum-patch-score", type=float, default=0.08)
    parser.add_argument("--minimum-supported-fraction", type=float, default=0.10)
    parser.add_argument("--support-distance-fraction", type=float, default=0.018)
    parser.add_argument("--support-angle-degrees", type=float, default=55.0)
    parser.add_argument("--attachment-distance-fraction", type=float, default=0.026)
    parser.add_argument("--minimum-attachment-fraction", type=float, default=0.03)
    args = parser.parse_args()
    if args.output_dir.exists():
        raise FileExistsError(f"immutable output already exists: {args.output_dir}")

    run = PersistedVggtRun.load(args.vggt_envelope.resolve())
    source_centers, target_centers = [], []
    for frame in run.frames:
        observation = args.agreement_observations_dir.resolve() / f"{Path(frame.frame_name).stem}.npz"
        if not observation.is_file():
            continue
        with np.load(observation) as payload:
            source_centers.append(camera_center(np.asarray(payload["world_to_camera"], dtype=np.float64)))
        target_centers.append(camera_center(frame.camera.world_to_camera))
    if len(source_centers) < 3:
        raise RuntimeError("fewer than three common cameras for agreement alignment")
    rotation, scale, translation = align_similarity(
        np.stack(source_centers), np.stack(target_centers)
    )

    with np.load(args.agreement_points.resolve()) as payload:
        agreement_points = np.asarray(payload["points"], dtype=np.float64)
        agreement_normals = np.asarray(payload["normals"], dtype=np.float64)
    agreement_points = scale * agreement_points @ rotation + translation
    agreement_normals, agreement_normal_valid = unit_rows(agreement_normals @ rotation)

    with np.load(args.donor_points.resolve()) as payload:
        donor_points = np.asarray(payload["points"], dtype=np.float64)
        donor_normals = np.asarray(payload["normals"], dtype=np.float64)
        distance_to_base = np.asarray(payload["distance_to_base"], dtype=np.float64)
        donor_payload = {key: np.asarray(payload[key]) for key in payload.files}
    donor_normals, donor_normal_valid = unit_rows(donor_normals)
    with np.load(args.base_points.resolve()) as payload:
        base_points = np.asarray(payload["points"], dtype=np.float64)
    low, high = np.quantile(base_points, (0.01, 0.99), axis=0)
    diagonal = float(np.linalg.norm(high - low))

    distances, nearest = cKDTree(agreement_points).query(donor_points, workers=-1)
    paired_normals = agreement_normals[nearest]
    valid_normals = donor_normal_valid & agreement_normal_valid[nearest]
    cosine = np.abs(np.einsum("ij,ij->i", donor_normals, paired_normals))
    angles = np.degrees(np.arccos(np.clip(cosine, -1.0, 1.0)))
    angles[~valid_normals] = 90.0
    soft = soft_agreement(
        distances,
        angles,
        distance_sigma=diagonal * args.distance_sigma_fraction,
        angle_sigma_degrees=args.angle_sigma_degrees,
    )
    if args.patch_mode == "input":
        if "patch_id" not in donor_payload:
            raise RuntimeError("input patch mode requires donor_points patch_id")
        labels = input_patch_labels(donor_payload["patch_id"], len(donor_points))
    elif args.patch_mode == "grid":
        labels = grid_patch_labels(donor_points, diagonal * args.grid_patch_fraction)
    else:
        labels = connected_voxel_labels(
            donor_points, diagonal * args.voxel_cell_fraction
        )
    supported = (
        (distances <= diagonal * args.support_distance_fraction)
        & (angles <= args.support_angle_degrees)
        & valid_normals
    )
    attached = distance_to_base <= diagonal * args.attachment_distance_fraction

    patch_rows = []
    accepted_patch_ids = []
    for patch_id in np.unique(labels):
        selected = labels == patch_id
        count = int(selected.sum())
        score = float(np.median(soft[selected]))
        supported_fraction = float(supported[selected].mean())
        attachment_fraction = float(attached[selected].mean())
        accepted = (
            count >= args.minimum_patch_points
            and score >= args.minimum_patch_score
            and supported_fraction >= args.minimum_supported_fraction
            and attachment_fraction >= args.minimum_attachment_fraction
        )
        if accepted:
            accepted_patch_ids.append(int(patch_id))
        patch_rows.append(
            {
                "patch_id": int(patch_id),
                "points": count,
                "soft_score_median": score,
                "soft_score_p25": float(np.quantile(soft[selected], 0.25)),
                "supported_fraction": supported_fraction,
                "attachment_fraction": attachment_fraction,
                "agreement_distance_fraction_p50": float(np.median(distances[selected]) / diagonal),
                "agreement_normal_angle_p50": float(np.median(angles[selected])),
                "bounds_low": donor_points[selected].min(axis=0).tolist(),
                "bounds_high": donor_points[selected].max(axis=0).tolist(),
                "accepted": accepted,
            }
        )
    accepted_points = np.isin(labels, accepted_patch_ids)
    if accepted_points.sum() < 1000:
        raise RuntimeError(f"soft patch scoring retained too few donors: {int(accepted_points.sum())}")

    args.output_dir.mkdir(parents=True)
    output_path = args.output_dir / "accepted_donor_patches.npz"
    output_payload = {
        key: value[accepted_points] for key, value in donor_payload.items()
    }
    output_payload["patch_id"] = labels[accepted_points]
    output_payload["mapanything_distance"] = distances[accepted_points].astype(
        np.float32
    )
    output_payload["mapanything_normal_angle_degrees"] = angles[
        accepted_points
    ].astype(np.float32)
    output_payload["mapanything_soft_support"] = soft[accepted_points].astype(
        np.float32
    )
    np.savez_compressed(output_path, **output_payload)
    patch_rows.sort(key=lambda row: (not row["accepted"], -row["points"]))
    aligned_centers = scale * np.stack(source_centers) @ rotation + translation
    center_errors = np.linalg.norm(aligned_centers - np.stack(target_centers), axis=1)
    path_extent = float(np.linalg.norm(np.ptp(np.stack(target_centers), axis=0)))
    report = {
        "schema_version": 1,
        "stage": "soft_connected_donor_patch_scoring",
        "status": "succeeded",
        "colmap_used": False,
        "alignment": {
            "common_cameras": len(source_centers),
            "scale": scale,
            "rotation": rotation.tolist(),
            "translation": translation.tolist(),
            "center_error_fraction_path_p50": float(np.median(center_errors) / path_extent),
            "center_error_fraction_path_p95": float(np.quantile(center_errors, 0.95) / path_extent),
        },
        "settings": vars(args) | {"output_dir": str(args.output_dir.resolve())},
        "selection": {
            "input_points": int(len(donor_points)),
            "patches": len(patch_rows),
            "accepted_patches": len(accepted_patch_ids),
            "accepted_points": int(accepted_points.sum()),
            "accepted_fraction": float(accepted_points.mean()),
            "base_diagonal": diagonal,
        },
        "patches": patch_rows,
        "artifacts": {"accepted_donor_patches": str(output_path.resolve())},
    }
    # Path objects in argparse settings are made explicit for JSON stability.
    report["settings"] = {
        key: str(value.resolve()) if isinstance(value, Path) else value
        for key, value in report["settings"].items()
    }
    (args.output_dir / "report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({"status": "succeeded", "selection": report["selection"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
