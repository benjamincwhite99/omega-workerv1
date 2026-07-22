"""Select donor surface patches that fill repeat VGGT-silhouette misses.

Selection uses one disjoint video half only. The donor and trusted carrier are
rendered with persisted VGGT cameras; donor faces receive support when they hit
target pixels missed by the carrier and contradiction when they hit background.
No COLMAP or Pi3X data is accepted.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import sparse
from scipy.sparse.csgraph import connected_components

from vggt_dsine_refiner.persisted_vggt import PersistedVggtRun
from vggt_dsine_refiner.vggt_carrier import warp_mask_to_model_grid

try:
    from workers.calibrate_scale_from_silhouettes import scaled_camera
except ImportError:
    from calibrate_scale_from_silhouettes import scaled_camera


def file_hash(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest().upper()


def supported_face_mask(
    support_views: np.ndarray,
    contradiction_views: np.ndarray,
    *,
    minimum_support_views: int,
    maximum_contradiction_views: int,
    minimum_support_ratio: float = 0.5,
) -> np.ndarray:
    support_views = np.asarray(support_views, dtype=np.int64)
    contradiction_views = np.asarray(contradiction_views, dtype=np.int64)
    if support_views.shape != contradiction_views.shape:
        raise ValueError("support and contradiction vectors must align")
    if (
        minimum_support_views < 1
        or maximum_contradiction_views < 0
        or not 0 < minimum_support_ratio <= 1
    ):
        raise ValueError("invalid view thresholds")
    ratio = support_views / np.maximum(support_views + contradiction_views, 1)
    return (
        (support_views >= minimum_support_views)
        & (contradiction_views <= maximum_contradiction_views)
        & (ratio >= minimum_support_ratio)
    )


def selected_face_components(face_adjacency: np.ndarray, selected: np.ndarray) -> np.ndarray:
    """Return compact component ids for selected faces and -1 otherwise."""
    selected = np.asarray(selected, dtype=bool)
    mapping = np.full(len(selected), -1, dtype=np.int64)
    mapping[selected] = np.arange(int(selected.sum()))
    adjacency = np.asarray(face_adjacency, dtype=np.int64)
    keep = selected[adjacency[:, 0]] & selected[adjacency[:, 1]]
    rows = mapping[adjacency[keep, 0]]
    cols = mapping[adjacency[keep, 1]]
    count = int(selected.sum())
    graph = sparse.coo_matrix(
        (np.ones(len(rows) * 2), (np.r_[rows, cols], np.r_[cols, rows])),
        shape=(count, count),
    ).tocsr()
    _, labels = connected_components(graph, directed=False)
    result = np.full(len(selected), -1, dtype=np.int32)
    result[selected] = labels.astype(np.int32)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--carrier", type=Path, required=True)
    parser.add_argument("--donor", type=Path, required=True)
    parser.add_argument("--vggt-envelope", type=Path, required=True)
    parser.add_argument("--masks-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--render-size", type=int, default=256)
    parser.add_argument("--frame-stride", type=int, default=2)
    parser.add_argument("--frame-offset", type=int, default=0)
    parser.add_argument("--minimum-support-views", type=int, default=2)
    parser.add_argument("--maximum-contradiction-views", type=int, default=1)
    parser.add_argument("--minimum-support-ratio", type=float, default=0.5)
    parser.add_argument("--evidence-cell-fraction", type=float, default=0.01)
    parser.add_argument("--minimum-gap-fraction", type=float, default=0.002)
    parser.add_argument("--maximum-gap-fraction", type=float, default=0.035)
    parser.add_argument("--minimum-patch-faces", type=int, default=20)
    parser.add_argument(
        "--allow-open-donor",
        action="store_true",
        help="permit an open evidence-only donor; the carrier must remain watertight",
    )
    args = parser.parse_args()
    if args.output_dir.exists():
        raise FileExistsError(f"immutable output already exists: {args.output_dir}")
    if (
        args.render_size < 64
        or args.frame_stride < 2
        or not 0 <= args.frame_offset < args.frame_stride
        or args.minimum_gap_fraction < 0
        or args.maximum_gap_fraction <= args.minimum_gap_fraction
        or args.evidence_cell_fraction <= 0
        or args.minimum_patch_faces < 1
    ):
        raise ValueError("invalid donor-patch settings")

    import open3d as o3d
    from scipy.spatial import cKDTree
    import trimesh

    carrier_path = args.carrier.resolve()
    donor_path = args.donor.resolve()
    carrier = trimesh.load(carrier_path, force="mesh", process=True)
    donor = trimesh.load(donor_path, force="mesh", process=True)
    if not carrier.is_watertight:
        raise RuntimeError("carrier must be watertight")
    if not donor.is_watertight and not args.allow_open_donor:
        raise RuntimeError("donor must be watertight unless --allow-open-donor is set")
    run = PersistedVggtRun.load(args.vggt_envelope.resolve())
    masks_dir = args.masks_dir.resolve()

    def scene_for(mesh):
        legacy = o3d.geometry.TriangleMesh(
            o3d.utility.Vector3dVector(np.asarray(mesh.vertices)),
            o3d.utility.Vector3iVector(np.asarray(mesh.faces)),
        )
        scene = o3d.t.geometry.RaycastingScene()
        scene.add_triangles(o3d.t.geometry.TriangleMesh.from_legacy(legacy))
        return scene

    carrier_scene = scene_for(carrier)
    donor_scene = scene_for(donor)
    centers = np.asarray(donor.triangles_center, dtype=np.float64)
    normals = np.asarray(donor.face_normals, dtype=np.float64)
    low, high = np.quantile(np.asarray(carrier.vertices), (0.01, 0.99), axis=0)
    diagonal = float(np.linalg.norm(high - low))
    cell_size = diagonal * args.evidence_cell_fraction
    _, face_cells = np.unique(
        np.floor((centers - centers.min(axis=0)) / cell_size).astype(np.int64),
        axis=0,
        return_inverse=True,
    )
    support = np.zeros(len(donor.faces), dtype=np.int32)
    contradiction = np.zeros(len(donor.faces), dtype=np.int32)
    cell_support = np.zeros(int(face_cells.max()) + 1, dtype=np.int32)
    cell_contradiction = np.zeros_like(cell_support)
    frame_rows = []
    frames = run.frames[args.frame_offset :: args.frame_stride]
    for frame in frames:
        camera = scaled_camera(frame.camera, args.render_size)
        rays = o3d.t.geometry.RaycastingScene.create_rays_pinhole(
            o3d.core.Tensor(camera.intrinsic.astype(np.float64)),
            o3d.core.Tensor(camera.world_to_camera.astype(np.float64)),
            camera.width,
            camera.height,
        )
        carrier_hits = carrier_scene.cast_rays(rays)
        donor_hits = donor_scene.cast_rays(rays)
        carrier_mask = np.isfinite(carrier_hits["t_hit"].numpy())
        donor_depth = donor_hits["t_hit"].numpy()
        donor_mask = np.isfinite(donor_depth)
        primitive = donor_hits["primitive_ids"].numpy().astype(np.int64)
        with Image.open(masks_dir / frame.frame_name) as image:
            source_mask = np.asarray(image.convert("L")) > 127
        target = warp_mask_to_model_grid(
            source_mask, frame.square_pad_coords, run.model_height, run.model_width
        )
        target = np.asarray(
            Image.fromarray(target).resize(
                (args.render_size, args.render_size), resample=Image.Resampling.NEAREST
            ),
            dtype=bool,
        )
        missing_hit = target & ~carrier_mask & donor_mask
        false_positive = ~target & donor_mask
        supported_faces = np.unique(primitive[missing_hit])
        contradicted_faces = np.unique(primitive[false_positive])
        support[supported_faces] += 1
        contradiction[contradicted_faces] += 1
        cell_support[np.unique(face_cells[supported_faces])] += 1
        cell_contradiction[np.unique(face_cells[contradicted_faces])] += 1
        frame_rows.append(
            {
                "frame_name": frame.frame_name,
                "carrier_false_negative_pixels": int(np.count_nonzero(target & ~carrier_mask)),
                "donor_recovered_pixels": int(np.count_nonzero(missing_hit)),
                "donor_false_positive_pixels": int(np.count_nonzero(false_positive)),
            }
        )

    selected_cells = supported_face_mask(
        cell_support,
        cell_contradiction,
        minimum_support_views=args.minimum_support_views,
        maximum_contradiction_views=args.maximum_contradiction_views,
        minimum_support_ratio=args.minimum_support_ratio,
    )
    selected = selected_cells[face_cells]
    distances = cKDTree(np.asarray(carrier.vertices)).query(centers, workers=-1)[0]
    selected &= distances >= diagonal * args.minimum_gap_fraction
    selected &= distances <= diagonal * args.maximum_gap_fraction
    labels = selected_face_components(np.asarray(donor.face_adjacency), selected)
    patch_sizes = np.bincount(labels[selected]) if selected.any() else np.empty(0, dtype=int)
    retained_labels = np.flatnonzero(patch_sizes >= args.minimum_patch_faces)
    selected &= np.isin(labels, retained_labels)
    if int(selected.sum()) < 20:
        raise RuntimeError(f"too few silhouette-supported donor faces: {int(selected.sum())}")
    unique_labels = np.unique(labels[selected])
    compact = {int(label): index for index, label in enumerate(unique_labels)}
    patch_id = np.asarray([compact[int(label)] for label in labels[selected]], dtype=np.int32)
    selected_support = cell_support[face_cells[selected]]
    selected_contradiction = cell_contradiction[face_cells[selected]]
    evidence = selected_support / np.maximum(
        selected_support + selected_contradiction, 1
    )
    output_path = args.output_dir / "silhouette_donor_patches.npz"
    args.output_dir.mkdir(parents=True)
    np.savez_compressed(
        output_path,
        points=centers[selected].astype(np.float32),
        normals=normals[selected].astype(np.float32),
        patch_id=patch_id,
        silhouette_support=evidence.astype(np.float32),
        mapanything_soft_support=evidence.astype(np.float32),
        support_views=selected_support,
        contradiction_views=selected_contradiction,
        distance_to_base=distances[selected].astype(np.float32),
    )
    patch_rows = []
    for current in np.unique(patch_id):
        chosen = patch_id == current
        patch_rows.append(
            {
                "patch_id": int(current),
                "faces": int(chosen.sum()),
                "support_views_p50": float(np.median(selected_support[chosen])),
                "contradiction_views_max": int(selected_contradiction[chosen].max()),
                "gap_fraction_p50": float(np.median(distances[selected][chosen]) / diagonal),
                "bounds_low": centers[selected][chosen].min(axis=0).tolist(),
                "bounds_high": centers[selected][chosen].max(axis=0).tolist(),
            }
        )
    patch_rows.sort(key=lambda row: -row["faces"])
    report = {
        "schema_version": 1,
        "stage": "select_disjoint_silhouette_supported_donor_patches",
        "status": "succeeded",
        "colmap_used": False,
        "pi3x_used": False,
        "inputs": {
            "carrier": str(carrier_path),
            "carrier_sha256": file_hash(carrier_path),
            "donor": str(donor_path),
            "donor_sha256": file_hash(donor_path),
            "vggt_envelope": str(run.envelope_dir),
            "masks_dir": str(masks_dir),
        },
        "settings": {key: str(value) if isinstance(value, Path) else value for key, value in vars(args).items()},
        "selection": {
            "views": len(frames),
            "split": f"frame_index modulo {args.frame_stride} equals {args.frame_offset}",
            "donor_faces": int(len(donor.faces)),
            "selected_faces": int(selected.sum()),
            "patches": len(patch_rows),
            "carrier_diagonal": diagonal,
            "evidence_cells": int(len(cell_support)),
            "evidence_cell_size": cell_size,
        },
        "frames": frame_rows,
        "patches": patch_rows,
        "output": str(output_path.resolve()),
        "output_sha256": file_hash(output_path),
    }
    (args.output_dir / "report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
