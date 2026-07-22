"""Keep DA3 donor samples independently supported by an aligned point cloud."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from vggt_dsine_refiner.persisted_vggt import PersistedVggtRun


def camera_center(world_to_camera: np.ndarray) -> np.ndarray:
    rotation = world_to_camera[:3, :3]
    translation = world_to_camera[:3, 3]
    return -rotation.T @ translation


def align_similarity(
    source: np.ndarray, target: np.ndarray
) -> tuple[np.ndarray, float, np.ndarray]:
    source_mean = source.mean(axis=0)
    target_mean = target.mean(axis=0)
    centered_source = source - source_mean
    centered_target = target - target_mean
    left, singular, right = np.linalg.svd(centered_source.T @ centered_target)
    rotation = left @ right
    if np.linalg.det(rotation) < 0:
        left[:, -1] *= -1
        rotation = left @ right
    scale = float(singular.sum() / np.sum(centered_source**2))
    translation = target_mean - scale * source_mean @ rotation
    return rotation, scale, translation


def unit_rows(values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    lengths = np.linalg.norm(values, axis=1)
    valid = lengths > 1e-12
    result = np.zeros_like(values, dtype=np.float64)
    result[valid] = values[valid] / lengths[valid, None]
    return result, valid


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--vggt-envelope", type=Path, required=True)
    parser.add_argument("--agreement-observations-dir", type=Path, required=True)
    parser.add_argument("--agreement-points", type=Path, required=True)
    parser.add_argument("--donor-points", type=Path, required=True)
    parser.add_argument("--base-points", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--maximum-distance-fraction", type=float, default=0.008)
    parser.add_argument("--maximum-normal-angle-degrees", type=float, default=25.0)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"immutable output already exists: {args.output}")

    run = PersistedVggtRun.load(args.vggt_envelope.resolve())
    observations = args.agreement_observations_dir.resolve()
    source_centers = []
    target_centers = []
    common_frames = []
    for frame in run.frames:
        observation = observations / f"{Path(frame.frame_name).stem}.npz"
        if not observation.is_file():
            continue
        with np.load(observation) as payload:
            source_camera = np.asarray(payload["world_to_camera"], dtype=np.float64)
        source_centers.append(camera_center(source_camera))
        target_centers.append(camera_center(frame.camera.world_to_camera))
        common_frames.append(frame.frame_name)
    if len(common_frames) < 3:
        raise RuntimeError("fewer than three common cameras for consensus alignment")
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
    donor_normals, donor_normal_valid = unit_rows(donor_normals)
    with np.load(args.base_points.resolve()) as payload:
        base_points = np.asarray(payload["points"], dtype=np.float64)
    low, high = np.quantile(base_points, (0.01, 0.99), axis=0)
    diagonal = float(np.linalg.norm(high - low))

    distances, indices = cKDTree(agreement_points).query(donor_points, workers=-1)
    paired_normals = agreement_normals[indices]
    valid_normals = donor_normal_valid & agreement_normal_valid[indices]
    cosine = np.einsum("ij,ij->i", donor_normals, paired_normals)
    angles = np.degrees(np.arccos(np.clip(cosine, -1.0, 1.0)))
    selected = (
        (distances <= diagonal * args.maximum_distance_fraction)
        & valid_normals
        & (angles <= args.maximum_normal_angle_degrees)
    )
    if selected.sum() < 1000:
        raise RuntimeError(
            f"consensus retained too few donor samples: {int(selected.sum())}"
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        args.output,
        points=donor_points[selected].astype(np.float32),
        normals=donor_normals[selected].astype(np.float32),
        agreement_distance=distances[selected].astype(np.float32),
        agreement_normal_angle_degrees=angles[selected].astype(np.float32),
    )
    aligned_centers = scale * np.stack(source_centers) @ rotation + translation
    center_errors = np.linalg.norm(aligned_centers - np.stack(target_centers), axis=1)
    path_extent = float(np.linalg.norm(np.ptp(np.stack(target_centers), axis=0)))
    report = {
        "schema_version": 1,
        "stage": "aligned_donor_consensus",
        "status": "succeeded",
        "colmap_used": False,
        "settings": {
            "maximum_distance_fraction": args.maximum_distance_fraction,
            "maximum_normal_angle_degrees": args.maximum_normal_angle_degrees,
        },
        "alignment": {
            "common_frames": len(common_frames),
            "scale": scale,
            "rotation": rotation.tolist(),
            "translation": translation.tolist(),
            "center_error_fraction_path_p50": float(np.median(center_errors) / path_extent),
            "center_error_fraction_path_p95": float(np.quantile(center_errors, 0.95) / path_extent),
        },
        "selection": {
            "input_donor_count": int(len(donor_points)),
            "retained_count": int(selected.sum()),
            "retained_fraction": float(selected.mean()),
            "base_diagonal": diagonal,
            "agreement_distance_fraction_p50": float(np.median(distances[selected]) / diagonal),
            "agreement_distance_fraction_p95": float(np.quantile(distances[selected], 0.95) / diagonal),
            "agreement_normal_angle_p50": float(np.median(angles[selected])),
            "agreement_normal_angle_p95": float(np.quantile(angles[selected], 0.95)),
        },
        "artifacts": {"output": str(args.output.resolve())},
    }
    report_path = args.output.with_suffix(".json")
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
