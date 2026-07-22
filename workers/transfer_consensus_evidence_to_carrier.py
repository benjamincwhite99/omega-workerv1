"""Transfer only normal offsets supported by at least two independent models."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import warnings

import numpy as np

try:
    from workers.filter_donor_consensus import align_similarity, camera_center
    from workers.transfer_evidence_to_carrier import (
        metrics,
        feather_normal_offsets,
        normalize,
        patch_selection_mask,
        robust_normal_offsets,
    )
except ImportError:
    from filter_donor_consensus import align_similarity, camera_center
    from transfer_evidence_to_carrier import (
        metrics,
        feather_normal_offsets,
        normalize,
        patch_selection_mask,
        robust_normal_offsets,
    )
from vggt_dsine_refiner.persisted_vggt import PersistedVggtRun


def file_hash(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest().upper()


def pair_consensus_offsets(
    offsets: np.ndarray,
    valid: np.ndarray,
    maximum_difference: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return the median agreeing pair estimate for each vertex."""

    offsets = np.asarray(offsets, dtype=np.float64)
    valid = np.asarray(valid, dtype=bool)
    if offsets.ndim != 2 or valid.shape != offsets.shape or offsets.shape[1] < 2:
        raise ValueError("offset and validity arrays must have shape (vertices, models>=2)")
    if maximum_difference <= 0:
        raise ValueError("maximum difference must be positive")
    pair_values = []
    pair_valid = []
    for left in range(offsets.shape[1]):
        for right in range(left + 1, offsets.shape[1]):
            agreed = (
                valid[:, left]
                & valid[:, right]
                & (np.abs(offsets[:, left] - offsets[:, right]) <= maximum_difference)
            )
            pair_valid.append(agreed)
            pair_values.append(0.5 * (offsets[:, left] + offsets[:, right]))
    pair_valid_array = np.stack(pair_valid, axis=1)
    pair_value_array = np.stack(pair_values, axis=1)
    masked = np.where(pair_valid_array, pair_value_array, np.nan)
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="All-NaN slice encountered")
        consensus = np.nanmedian(masked, axis=1)
    accepted = pair_valid_array.any(axis=1)
    consensus[~accepted] = 0.0
    return consensus, accepted, pair_valid_array


def align_evidence_by_cameras(
    run: PersistedVggtRun,
    observations_dir: Path,
    points: np.ndarray,
    normals: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, dict[str, object]]:
    source_centers = []
    target_centers = []
    for frame in run.frames:
        path = observations_dir / f"{Path(frame.frame_name).stem}.npz"
        if not path.is_file():
            continue
        with np.load(path) as payload:
            source_centers.append(camera_center(np.asarray(payload["world_to_camera"])))
        target_centers.append(camera_center(frame.camera.world_to_camera))
    if len(source_centers) < 3:
        raise RuntimeError("fewer than three common cameras for evidence alignment")
    source_centers_array = np.stack(source_centers)
    target_centers_array = np.stack(target_centers)
    rotation, scale, translation = align_similarity(
        source_centers_array, target_centers_array
    )
    aligned_centers = scale * source_centers_array @ rotation + translation
    errors = np.linalg.norm(aligned_centers - target_centers_array, axis=1)
    path_extent = float(np.linalg.norm(np.ptp(target_centers_array, axis=0)))
    return (
        scale * points @ rotation + translation,
        normalize(normals @ rotation),
        {
            "common_cameras": len(source_centers),
            "scale": scale,
            "rotation": rotation.tolist(),
            "translation": translation.tolist(),
            "center_error_fraction_path_p50": float(np.median(errors) / path_extent),
            "center_error_fraction_path_p95": float(np.quantile(errors, 0.95) / path_extent),
        },
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--carrier", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, action="append", default=[])
    parser.add_argument("--aligned-evidence", type=Path)
    parser.add_argument("--alignment-observations-dir", type=Path)
    parser.add_argument("--vggt-envelope", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--neighbors", type=int, default=8)
    parser.add_argument("--maximum-match-distance", type=float, default=0.006)
    parser.add_argument("--minimum-normal-dot", type=float, default=0.70)
    parser.add_argument("--maximum-mad", type=float, default=0.0015)
    parser.add_argument("--maximum-agreement-difference", type=float, default=0.001)
    parser.add_argument("--minimum-agreeing-models", type=int, choices=(2, 3), default=2)
    parser.add_argument("--maximum-displacement", type=float, default=0.001)
    parser.add_argument("--smoothing-iterations", type=int, default=3)
    parser.add_argument("--smoothing-weight", type=float, default=0.35)
    parser.add_argument(
        "--evidence-patch-id",
        type=int,
        action="append",
        help="filter each frame-aligned evidence payload by persisted patch_id",
    )
    parser.add_argument("--feather-rings", type=int, default=0)
    parser.add_argument("--feather-decay", type=float, default=0.5)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"immutable output already exists: {args.output}")
    if len(args.evidence) + int(args.aligned_evidence is not None) < 2:
        raise ValueError("at least two evidence models are required")
    aligned_requested = args.aligned_evidence is not None
    if aligned_requested != bool(args.alignment_observations_dir and args.vggt_envelope):
        raise ValueError("aligned evidence requires observations and a VGGT envelope")

    import trimesh

    carrier_path = args.carrier.resolve()
    carrier = trimesh.load(carrier_path, force="mesh", process=True)
    if not carrier.is_watertight or not carrier.is_winding_consistent:
        raise RuntimeError("carrier failed topology gate")
    before = metrics(carrier)
    vertices = np.asarray(carrier.vertices, dtype=np.float64)
    normals = normalize(np.asarray(carrier.vertex_normals, dtype=np.float64))
    evidence_paths = [path.resolve() for path in args.evidence]
    if args.aligned_evidence:
        evidence_paths.append(args.aligned_evidence.resolve())
    model_offsets = []
    model_valid = []
    model_reports = []
    alignment = None
    for index, path in enumerate(evidence_paths):
        with np.load(path) as payload:
            points = np.asarray(payload["points"], dtype=np.float64)
            point_normals = normalize(np.asarray(payload["normals"], dtype=np.float64))
            patch_ids = np.asarray(payload["patch_id"]) if "patch_id" in payload else None
        if args.evidence_patch_id and not (
            aligned_requested and index == len(evidence_paths) - 1
        ):
            selected = patch_selection_mask(
                patch_ids,
                args.evidence_patch_id,
                len(points),
            )
            points = points[selected]
            point_normals = point_normals[selected]
        if aligned_requested and index == len(evidence_paths) - 1:
            run = PersistedVggtRun.load(args.vggt_envelope.resolve())
            points, point_normals, alignment = align_evidence_by_cameras(
                run,
                args.alignment_observations_dir.resolve(),
                points,
                point_normals,
            )
        offsets, accepted, support, mad = robust_normal_offsets(
            vertices,
            normals,
            points,
            point_normals,
            neighbors=args.neighbors,
            maximum_match_distance=args.maximum_match_distance,
            minimum_normal_dot=args.minimum_normal_dot,
            maximum_mad=args.maximum_mad,
        )
        model_offsets.append(offsets)
        model_valid.append(accepted)
        model_reports.append(
            {
                "path": str(path),
                "sha256": file_hash(path),
                "point_count": int(len(points)),
                "accepted_vertices": int(accepted.sum()),
                "accepted_fraction": float(accepted.mean()),
                "support_p50": float(np.median(support[accepted])) if accepted.any() else 0.0,
                "mad_p95": float(np.quantile(mad[accepted], 0.95)) if accepted.any() else 0.0,
            }
        )
    stacked_offsets = np.stack(model_offsets, axis=1)
    stacked_valid = np.stack(model_valid, axis=1)
    pair_offsets, pair_accepted, pairs = pair_consensus_offsets(
        stacked_offsets, stacked_valid, args.maximum_agreement_difference
    )
    if args.minimum_agreeing_models == 2:
        offsets, accepted = pair_offsets, pair_accepted
    else:
        if stacked_offsets.shape[1] != 3:
            raise ValueError("three-model consensus requires exactly three evidence models")
        spread = np.ptp(stacked_offsets, axis=1)
        accepted = stacked_valid.all(axis=1) & (
            spread <= args.maximum_agreement_difference
        )
        offsets = np.median(stacked_offsets, axis=1)
        offsets[~accepted] = 0.0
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
        raise RuntimeError("consensus evidence transfer broke carrier topology")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    carrier.export(args.output)
    reloaded = trimesh.load(args.output, force="mesh", process=True)
    if not reloaded.is_watertight or not reloaded.is_winding_consistent:
        args.output.unlink(missing_ok=True)
        raise RuntimeError("reloaded consensus mesh failed topology gate")
    values = np.abs(offsets[accepted])
    pair_labels = []
    for left in range(len(evidence_paths)):
        for right in range(left + 1, len(evidence_paths)):
            pair_labels.append(f"{left}+{right}")
    report = {
        "schema_version": 1,
        "stage": "multi_model_consensus_evidence_transfer",
        "status": "succeeded",
        "colmap_used": False,
        "inputs": {"carrier": str(carrier_path), "carrier_sha256": file_hash(carrier_path)},
        "models": model_reports,
        "alignment": alignment,
        "settings": {
            "neighbors": args.neighbors,
            "maximum_match_distance": args.maximum_match_distance,
            "minimum_normal_dot": args.minimum_normal_dot,
            "maximum_mad": args.maximum_mad,
            "maximum_agreement_difference": args.maximum_agreement_difference,
            "minimum_agreeing_models": args.minimum_agreeing_models,
            "maximum_displacement": args.maximum_displacement,
            "smoothing_iterations": args.smoothing_iterations,
            "smoothing_weight": args.smoothing_weight,
            "evidence_patch_ids": args.evidence_patch_id,
            "feather_rings": args.feather_rings,
            "feather_decay": args.feather_decay,
        },
        "mapping": {
            "accepted_vertices": int(accepted.sum()),
            "moved_vertices": int(movable.sum()),
            "accepted_fraction": float(accepted.mean()),
            "pair_counts": {
                label: int(pairs[:, index].sum()) for index, label in enumerate(pair_labels)
            },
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
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
