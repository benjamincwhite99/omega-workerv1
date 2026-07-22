"""Select object scale from VGGT cameras and input silhouettes only.

This is deliberately baseline-blind: neither COLMAP geometry nor COLMAP cameras
are accepted as inputs.  Odd/even frame splits keep scale selection separate
from its reported held-out check.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import time

import numpy as np
from PIL import Image

from vggt_dsine_refiner.contracts import Camera
from vggt_dsine_refiner.persisted_vggt import PersistedVggtRun
from vggt_dsine_refiner.vggt_carrier import warp_mask_to_model_grid


def mask_iou(rendered: np.ndarray, target: np.ndarray) -> float:
    rendered = np.asarray(rendered, dtype=bool)
    target = np.asarray(target, dtype=bool)
    if rendered.shape != target.shape:
        raise ValueError("rendered and target masks must align")
    union = np.count_nonzero(rendered | target)
    return float(np.count_nonzero(rendered & target) / union) if union else 1.0


def choose_scale(rows: list[dict[str, object]], split: str = "selection") -> float:
    eligible = [row for row in rows if row["split"] == split]
    if not eligible:
        raise ValueError(f"no rows for split: {split}")
    grouped: dict[float, list[float]] = {}
    for row in eligible:
        grouped.setdefault(float(row["scale"]), []).append(float(row["iou"]))
    # Prefer the scale closest to one when scores are exactly tied.
    ranked = sorted(
        ((float(np.median(values)), -abs(scale - 1.0), scale) for scale, values in grouped.items()),
        reverse=True,
    )
    return float(ranked[0][2])


def scale_vertices_for_mode(
    vertices: np.ndarray,
    scale: float,
    *,
    mode: str,
    origin: np.ndarray,
    principal_axis: np.ndarray | None = None,
) -> np.ndarray:
    vertices = np.asarray(vertices, dtype=np.float64)
    if mode == "isotropic":
        return origin + scale * (vertices - origin)
    if mode != "principal_axis" or principal_axis is None:
        raise ValueError("principal-axis mode requires an axis")
    projected = (vertices - origin) @ principal_axis
    return vertices + (scale - 1.0) * projected[:, None] * principal_axis[None, :]


def scaled_camera(camera: Camera, size: int) -> Camera:
    sx = size / camera.width
    sy = size / camera.height
    intrinsic = camera.intrinsic.copy()
    intrinsic[0] *= sx
    intrinsic[1] *= sy
    return Camera(
        camera.frame_name,
        size,
        size,
        intrinsic,
        camera.world_to_camera.copy(),
    ).validated()


def file_hash(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest().upper()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mesh", type=Path, required=True)
    parser.add_argument("--vggt-envelope", type=Path, required=True)
    parser.add_argument("--masks-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--minimum-scale", type=float, default=0.94)
    parser.add_argument("--maximum-scale", type=float, default=1.02)
    parser.add_argument("--scale-step", type=float, default=0.005)
    parser.add_argument("--render-size", type=int, default=256)
    parser.add_argument("--maximum-faces", type=int, default=60000)
    parser.add_argument("--frame-stride", type=int, default=2)
    parser.add_argument("--frame-offset", type=int, default=0)
    parser.add_argument("--mask-erode-px", type=int, default=0)
    parser.add_argument("--mode", choices=("isotropic", "principal_axis"), default="isotropic")
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"immutable output already exists: {args.output}")
    if not 0.5 <= args.minimum_scale <= args.maximum_scale <= 1.5:
        raise ValueError("invalid scale interval")
    if (
        args.scale_step <= 0
        or args.render_size < 64
        or args.frame_stride < 1
        or not 0 <= args.frame_offset < args.frame_stride
    ):
        raise ValueError("invalid calibration settings")

    import open3d as o3d
    from scipy.ndimage import binary_erosion
    import trimesh

    started = time.monotonic()
    source = args.mesh.resolve()
    run = PersistedVggtRun.load(args.vggt_envelope.resolve())
    mesh = trimesh.load(source, force="mesh", process=True)
    if not mesh.is_watertight or not mesh.is_winding_consistent:
        raise RuntimeError("source mesh failed topology gate")
    principal_axis = None
    if args.mode == "principal_axis":
        origin = np.asarray(mesh.vertices, dtype=np.float64).mean(axis=0)
        centered = np.asarray(mesh.vertices, dtype=np.float64) - origin
        _, vectors = np.linalg.eigh(centered.T @ centered / len(centered))
        principal_axis = vectors[:, -1]
    else:
        origin = np.asarray(mesh.bounds, dtype=np.float64).mean(axis=0)

    legacy = o3d.geometry.TriangleMesh(
        o3d.utility.Vector3dVector(np.asarray(mesh.vertices)),
        o3d.utility.Vector3iVector(np.asarray(mesh.faces)),
    )
    if len(mesh.faces) > args.maximum_faces:
        legacy = legacy.simplify_quadric_decimation(args.maximum_faces)
    base_vertices = np.asarray(legacy.vertices, dtype=np.float64)
    faces = np.asarray(legacy.triangles, dtype=np.int32)

    frame_data = []
    sampled_frames = run.frames[args.frame_offset :: args.frame_stride]
    for frame_index, frame in enumerate(sampled_frames):
        mask_path = args.masks_dir.resolve() / frame.frame_name
        with Image.open(mask_path) as image:
            source_mask = np.asarray(image.convert("L")) > 127
        mask = warp_mask_to_model_grid(
            source_mask,
            frame.square_pad_coords,
            run.model_height,
            run.model_width,
        )
        mask = np.asarray(
            Image.fromarray(mask).resize(
                (args.render_size, args.render_size), resample=Image.Resampling.NEAREST
            ),
            dtype=bool,
        )
        if args.mask_erode_px:
            mask = binary_erosion(mask, iterations=args.mask_erode_px)
        split = "selection" if frame_index % 2 == 0 else "held_out"
        frame_data.append((frame.frame_name, split, scaled_camera(frame.camera, args.render_size), mask))

    scales = np.arange(
        args.minimum_scale,
        args.maximum_scale + args.scale_step * 0.25,
        args.scale_step,
        dtype=np.float64,
    )
    rows: list[dict[str, object]] = []
    for scale in scales:
        vertices = scale_vertices_for_mode(
            base_vertices,
            float(scale),
            mode=args.mode,
            origin=origin,
            principal_axis=principal_axis,
        )
        tensor_mesh = o3d.t.geometry.TriangleMesh(
            o3d.core.Tensor(vertices.astype(np.float32)),
            o3d.core.Tensor(faces),
        )
        scene = o3d.t.geometry.RaycastingScene()
        scene.add_triangles(tensor_mesh)
        for frame_name, split, camera, target in frame_data:
            rays = o3d.t.geometry.RaycastingScene.create_rays_pinhole(
                o3d.core.Tensor(camera.intrinsic.astype(np.float64)),
                o3d.core.Tensor(camera.world_to_camera.astype(np.float64)),
                camera.width,
                camera.height,
            )
            rendered = np.isfinite(scene.cast_rays(rays)["t_hit"].numpy())
            intersection = np.count_nonzero(rendered & target)
            rows.append(
                {
                    "scale": float(scale),
                    "frame_name": frame_name,
                    "split": split,
                    "iou": mask_iou(rendered, target),
                    "false_negative_fraction": float(np.count_nonzero(target & ~rendered) / max(np.count_nonzero(target), 1)),
                    "false_positive_fraction": float(np.count_nonzero(rendered & ~target) / max(np.count_nonzero(rendered), 1)),
                    "intersection_pixels": int(intersection),
                }
            )

    selected = choose_scale(rows)
    summary = []
    for scale in scales:
        item: dict[str, object] = {"scale": float(scale)}
        for split in ("selection", "held_out"):
            values = [float(row["iou"]) for row in rows if row["split"] == split and np.isclose(row["scale"], scale)]
            item[f"{split}_iou_median"] = float(np.median(values)) if values else None
            item[f"{split}_iou_p10"] = float(np.quantile(values, 0.1)) if values else None
        summary.append(item)

    report = {
        "schema_version": 1,
        "stage": "baseline_blind_silhouette_scale_calibration",
        "status": "succeeded",
        "colmap_used": False,
        "inputs": {
            "mesh": str(source),
            "mesh_sha256": file_hash(source),
            "vggt_envelope": str(run.envelope_dir),
            "masks_dir": str(args.masks_dir.resolve()),
        },
        "settings": {
            "minimum_scale": args.minimum_scale,
            "maximum_scale": args.maximum_scale,
            "scale_step": args.scale_step,
            "render_size": args.render_size,
            "maximum_faces": args.maximum_faces,
            "raster_faces": int(len(faces)),
            "frame_stride": args.frame_stride,
            "frame_offset": args.frame_offset,
            "mask_erode_px": args.mask_erode_px,
            "mode": args.mode,
            "origin": origin.tolist(),
            "principal_axis": principal_axis.tolist() if principal_axis is not None else None,
            "selection_split": "alternating sampled frames starting with the first",
        },
        "selected_scale": selected,
        "scale_summary": summary,
        "frames": rows,
        "elapsed_seconds": time.monotonic() - started,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    temporary.replace(args.output)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
