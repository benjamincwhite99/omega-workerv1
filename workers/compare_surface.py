"""Compare a VGGT-native candidate to the HQ surface through camera alignment."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

try:
    from workers.compare_camera_paths import align_similarity, camera_center, optical_axis
except ModuleNotFoundError:  # Direct ``python workers/...`` execution.
    from compare_camera_paths import align_similarity, camera_center, optical_axis
from vggt_dsine_refiner.persisted_vggt import PersistedVggtRun


def _largest(mesh):
    pieces = list(mesh.split(only_watertight=False))
    return max(pieces, key=lambda item: item.area) if pieces else mesh


def _load_mesh(path: Path):
    """Load ordinary mesh files or the indexed NPZ artifacts used by this repo."""

    import trimesh

    if path.suffix.lower() == ".npz":
        with np.load(path) as payload:
            return trimesh.Trimesh(
                vertices=np.asarray(payload["vertices"], dtype=np.float64),
                faces=np.asarray(payload["faces"], dtype=np.int64),
                process=True,
            )
    return trimesh.load(path, force="mesh", process=True)


def _scale_principal_axis(vertices: np.ndarray, scale: float) -> np.ndarray:
    if not 0.5 <= scale <= 1.5:
        raise ValueError("principal-axis scale must be in [0.5, 1.5]")
    vertices = np.asarray(vertices, dtype=np.float64)
    origin = vertices.mean(axis=0)
    centered = vertices - origin
    values, vectors = np.linalg.eigh(centered.T @ centered / len(centered))
    axis = vectors[:, int(np.argmax(values))]
    projected = centered @ axis
    return vertices + (scale - 1.0) * projected[:, None] * axis[None, :]


def _sample(mesh, count: int, seed: int) -> np.ndarray:
    import trimesh

    state = np.random.get_state()
    np.random.seed(seed)
    try:
        points, _ = trimesh.sample.sample_surface(mesh, count)
    finally:
        np.random.set_state(state)
    return points


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--envelope", type=Path, required=True)
    parser.add_argument("--reference-model", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=200_000)
    parser.add_argument("--frame-map", type=Path)
    parser.add_argument("--camera-observations-dir", type=Path)
    parser.add_argument("--principal-axis-scale", type=float)
    args = parser.parse_args()
    import pycolmap
    from scipy.spatial import cKDTree

    run = PersistedVggtRun.load(args.envelope)
    reconstruction = pycolmap.Reconstruction(str(args.reference_model.resolve()))
    reference = {}
    for image in reconstruction.images.values():
        transform = image.cam_from_world() if callable(image.cam_from_world) else image.cam_from_world
        matrix = np.eye(4)
        matrix[:3] = transform.matrix()
        reference[image.name] = matrix
    frame_map = {}
    if args.frame_map:
        frame_map = json.loads(args.frame_map.read_text(encoding="utf-8"))["accepted_mapping"]
    def reference_name(frame):
        if args.frame_map:
            return frame_map.get(frame.frame_name)
        return frame.frame_name

    observations_root = (
        args.camera_observations_dir.resolve() if args.camera_observations_dir else None
    )

    def source_camera(frame):
        if observations_root is None:
            return frame.camera.world_to_camera
        observation_path = observations_root / f"{Path(frame.frame_name).stem}.npz"
        if not observation_path.is_file():
            raise FileNotFoundError(observation_path)
        with np.load(observation_path) as observation:
            return np.asarray(observation["world_to_camera"], dtype=np.float64)

    common = [frame for frame in run.frames if reference_name(frame) in reference]
    source_cameras = [source_camera(frame) for frame in common]
    source_centers = np.stack([camera_center(camera) for camera in source_cameras])
    target_centers = np.stack(
        [camera_center(reference[reference_name(frame)]) for frame in common]
    )
    rotation, scale, translation = align_similarity(source_centers, target_centers)
    aligned_centers = scale * source_centers @ rotation + translation
    center_error = np.linalg.norm(aligned_centers - target_centers, axis=-1)
    path_extent = float(np.linalg.norm(np.ptp(target_centers, axis=0)))
    axis_error = []
    for frame, source_camera_matrix in zip(common, source_cameras):
        source_axis = optical_axis(source_camera_matrix) @ rotation
        target_axis = optical_axis(reference[reference_name(frame)])
        cosine = np.clip(np.dot(source_axis, target_axis), -1.0, 1.0)
        axis_error.append(np.degrees(np.arccos(cosine)))
    axis_error = np.asarray(axis_error)

    candidate = _largest(_load_mesh(args.candidate))
    baseline = _largest(_load_mesh(args.baseline))
    if args.principal_axis_scale is not None:
        candidate.vertices = _scale_principal_axis(
            np.asarray(candidate.vertices), args.principal_axis_scale
        )
    candidate.vertices = scale * np.asarray(candidate.vertices) @ rotation + translation
    candidate.remove_unreferenced_vertices()
    diagonal = float(np.linalg.norm(baseline.extents))
    candidate_points = _sample(candidate, args.samples, 17)
    baseline_points = _sample(baseline, args.samples, 23)
    candidate_to_baseline = cKDTree(baseline_points).query(candidate_points, workers=-1)[0]
    baseline_to_candidate = cKDTree(candidate_points).query(baseline_points, workers=-1)[0]

    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    baseline_scale = 1.0 / float(max(baseline.extents))
    baseline_bounds = baseline.bounds.copy()
    shift = np.array(
        [
            -(baseline_bounds[0, 0] + baseline_bounds[1, 0]) / 2,
            -(baseline_bounds[0, 1] + baseline_bounds[1, 1]) / 2,
            -baseline_bounds[0, 2],
        ]
    )
    for name, mesh in (("candidate_aligned", candidate), ("baseline", baseline)):
        vertices = (np.asarray(mesh.vertices) + shift) * baseline_scale
        np.savez_compressed(
            output / f"{name}.npz",
            vertices=vertices.astype(np.float32),
            faces=np.asarray(mesh.faces, dtype=np.int32),
        )
    report = {
        "alignment": {
            "common_cameras": len(common),
            "frame_map": str(args.frame_map.resolve()) if args.frame_map else None,
            "camera_source": (
                str(observations_root) if observations_root else "persisted_vggt_envelope"
            ),
            "scale": scale,
            "rotation": rotation.tolist(),
            "translation": translation.tolist(),
            "center_error_fraction_path_extent_p50": float(
                np.median(center_error) / path_extent
            ),
            "center_error_fraction_path_extent_p95": float(
                np.quantile(center_error, 0.95) / path_extent
            ),
            "optical_axis_error_degrees_p50": float(np.median(axis_error)),
            "optical_axis_error_degrees_p95": float(np.quantile(axis_error, 0.95)),
        },
        "baseline": {
            "vertices": int(len(baseline.vertices)),
            "triangles": int(len(baseline.faces)),
            "extents": baseline.extents.tolist(),
            "diagonal": diagonal,
        },
        "candidate": {
            "vertices": int(len(candidate.vertices)),
            "triangles": int(len(candidate.faces)),
            "extents": candidate.extents.tolist(),
            "principal_axis_scale": args.principal_axis_scale,
        },
        "surface_distance_fraction_baseline_diagonal": {
            "candidate_to_baseline_p50": float(np.median(candidate_to_baseline) / diagonal),
            "candidate_to_baseline_p95": float(np.quantile(candidate_to_baseline, 0.95) / diagonal),
            "baseline_to_candidate_p50": float(np.median(baseline_to_candidate) / diagonal),
            "baseline_to_candidate_p95": float(np.quantile(baseline_to_candidate, 0.95) / diagonal),
            "symmetric_mean": float(
                (candidate_to_baseline.mean() + baseline_to_candidate.mean()) / (2 * diagonal)
            ),
        },
        "artifacts": {
            "candidate_aligned": str(output / "candidate_aligned.npz"),
            "baseline": str(output / "baseline.npz"),
        },
    }
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
