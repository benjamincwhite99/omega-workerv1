"""Fit bounded carrier-normal offsets to VGGT-camera silhouettes.

The optimizer is production-blind: it accepts only a trusted mesh, persisted
VGGT cameras, and input-video masks.  It never reads COLMAP data or the HQ
evaluation surface.  Topology is fixed throughout optimization.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import time

import numpy as np
from PIL import Image

from vggt_dsine_refiner.persisted_vggt import PersistedVggtRun
from vggt_dsine_refiner.vggt_carrier import warp_mask_to_model_grid


def file_hash(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest().upper()


def camera_clip_matrix(camera, width: int, height: int) -> np.ndarray:
    """Return a row-vector world-to-clip matrix for OpenCV-style cameras."""
    intrinsic = np.asarray(camera.intrinsic, dtype=np.float64).copy()
    intrinsic[0] *= width / camera.width
    intrinsic[1] *= height / camera.height
    fx, fy = intrinsic[0, 0], intrinsic[1, 1]
    cx, cy = intrinsic[0, 2], intrinsic[1, 2]
    projection = np.array(
        [
            [2.0 * fx / width, 0.0, 2.0 * cx / width - 1.0, 0.0],
            [0.0, 2.0 * fy / height, 2.0 * cy / height - 1.0, 0.0],
            [0.0, 0.0, 0.5, 0.0],
            [0.0, 0.0, 1.0, 0.0],
        ],
        dtype=np.float64,
    )
    return np.asarray(camera.world_to_camera, dtype=np.float64).T @ projection.T


def soft_dice(alpha, target):
    import torch

    intersection = torch.sum(alpha * target, dim=(-2, -1))
    denominator = torch.sum(alpha, dim=(-2, -1)) + torch.sum(
        target, dim=(-2, -1)
    )
    return (2.0 * intersection + 1.0) / (denominator + 1.0)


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
    parser.add_argument("--mesh", type=Path, required=True)
    parser.add_argument("--vggt-envelope", type=Path, required=True)
    parser.add_argument("--masks-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--render-size", type=int, default=256)
    parser.add_argument("--iterations", type=int, default=160)
    parser.add_argument("--batch-views", type=int, default=2)
    parser.add_argument("--learning-rate", type=float, default=0.04)
    parser.add_argument("--maximum-displacement", type=float, default=0.002)
    parser.add_argument("--smoothness-weight", type=float, default=20.0)
    parser.add_argument("--magnitude-weight", type=float, default=2.0)
    parser.add_argument("--difficulty-power", type=float, default=0.0)
    parser.add_argument("--frame-stride", type=int, default=2)
    parser.add_argument("--training-offset", type=int, default=0)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"immutable output already exists: {args.output}")
    if (
        args.render_size < 64
        or args.iterations < 1
        or args.batch_views < 1
        or args.maximum_displacement <= 0
        or args.difficulty_power < 0
        or args.frame_stride < 2
        or not 0 <= args.training_offset < args.frame_stride
    ):
        raise ValueError("invalid silhouette-fit settings")

    import nvdiffrast.torch as dr
    import torch
    import trimesh

    started = time.monotonic()
    torch.manual_seed(47)
    source = args.mesh.resolve()
    envelope = args.vggt_envelope.resolve()
    masks_dir = args.masks_dir.resolve()
    mesh = trimesh.load(source, force="mesh", process=True)
    before = mesh_metrics(mesh)
    if not mesh.is_watertight or not mesh.is_winding_consistent:
        raise RuntimeError("source carrier failed topology gate")
    run = PersistedVggtRun.load(envelope)

    matrices, masks, frame_names, splits = [], [], [], []
    for index, frame in enumerate(run.frames):
        mask_path = masks_dir / frame.frame_name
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
                (args.render_size, args.render_size),
                resample=Image.Resampling.NEAREST,
            ),
            dtype=np.float32,
        )
        matrices.append(camera_clip_matrix(frame.camera, args.render_size, args.render_size))
        masks.append(mask)
        frame_names.append(frame.frame_name)
        splits.append(
            "training"
            if index % args.frame_stride == args.training_offset
            else "held_out"
        )

    device = torch.device("cuda")
    base_vertices = torch.tensor(
        np.asarray(mesh.vertices), dtype=torch.float32, device=device
    )
    normals = torch.tensor(
        np.asarray(mesh.vertex_normals), dtype=torch.float32, device=device
    )
    normals = torch.nn.functional.normalize(normals, dim=1)
    faces = torch.tensor(np.asarray(mesh.faces), dtype=torch.int32, device=device)
    edges = torch.tensor(np.asarray(mesh.edges_unique), dtype=torch.long, device=device)
    matrices_t = torch.tensor(np.stack(matrices), dtype=torch.float32, device=device)
    masks_t = torch.tensor(np.stack(masks), dtype=torch.float32, device=device)
    training = torch.tensor(
        [i for i, split in enumerate(splits) if split == "training"],
        dtype=torch.long,
        device=device,
    )
    held_out = torch.tensor(
        [i for i, split in enumerate(splits) if split == "held_out"],
        dtype=torch.long,
        device=device,
    )
    if len(training) < args.batch_views or not len(held_out):
        raise RuntimeError("insufficient training or held-out silhouettes")

    ctx = dr.RasterizeCudaContext()
    raw_offsets = torch.zeros(len(base_vertices), device=device, requires_grad=True)
    optimizer = torch.optim.Adam([raw_offsets], lr=args.learning_rate)

    def render(indices, vertices):
        ones = torch.ones((len(vertices), 1), device=device)
        homogeneous = torch.cat((vertices, ones), dim=1)
        clip = torch.einsum(
            "vi,bij->bvj", homogeneous, matrices_t[indices]
        ).contiguous()
        rast, _ = dr.rasterize(
            ctx, clip, faces, resolution=(args.render_size, args.render_size)
        )
        hard = (rast[..., 3] > 0).float()[..., None]
        alpha = dr.antialias(hard, rast, clip, faces)[..., 0]
        return alpha

    history = []
    for iteration in range(args.iterations):
        optimizer.zero_grad(set_to_none=True)
        offset = args.maximum_displacement * torch.tanh(raw_offsets)
        vertices = base_vertices + normals * offset[:, None]
        start = (iteration * args.batch_views) % len(training)
        batch = torch.cat((training, training))[start : start + args.batch_views]
        alpha = render(batch, vertices)
        per_view_loss = 1.0 - soft_dice(alpha, masks_t[batch])
        if args.difficulty_power:
            weights = per_view_loss.detach().pow(args.difficulty_power)
            silhouette_loss = torch.sum(weights * per_view_loss) / torch.sum(weights)
        else:
            silhouette_loss = per_view_loss.mean()
        edge_delta = offset[edges[:, 0]] - offset[edges[:, 1]]
        smoothness = torch.mean(edge_delta.square()) / (
            args.maximum_displacement**2
        )
        magnitude = torch.mean(offset.square()) / (args.maximum_displacement**2)
        loss = (
            silhouette_loss
            + args.smoothness_weight * smoothness
            + args.magnitude_weight * magnitude
        )
        loss.backward()
        optimizer.step()
        if iteration == 0 or (iteration + 1) % 20 == 0:
            history.append(
                {
                    "iteration": iteration + 1,
                    "loss": float(loss.detach()),
                    "silhouette_loss": float(silhouette_loss.detach()),
                    "smoothness": float(smoothness.detach()),
                    "magnitude": float(magnitude.detach()),
                }
            )

    with torch.no_grad():
        offset = args.maximum_displacement * torch.tanh(raw_offsets)
        fitted_vertices = base_vertices + normals * offset[:, None]
        view_rows = []
        for split_name, indices in (("training", training), ("held_out", held_out)):
            for chunk in indices.split(args.batch_views):
                before_alpha = render(chunk, base_vertices)
                after_alpha = render(chunk, fitted_vertices)
                before_dice = soft_dice(before_alpha, masks_t[chunk])
                after_dice = soft_dice(after_alpha, masks_t[chunk])
                for local, frame_index in enumerate(chunk.tolist()):
                    view_rows.append(
                        {
                            "frame_name": frame_names[frame_index],
                            "split": split_name,
                            "before_dice": float(before_dice[local]),
                            "after_dice": float(after_dice[local]),
                        }
                    )
        offsets_np = offset.cpu().numpy()
        mesh.vertices = fitted_vertices.cpu().numpy()

    if not mesh.is_watertight or not mesh.is_winding_consistent:
        raise RuntimeError("silhouette fitting broke carrier topology")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    mesh.export(args.output)
    reloaded = trimesh.load(args.output, force="mesh", process=True)
    if not reloaded.is_watertight or not reloaded.is_winding_consistent:
        args.output.unlink(missing_ok=True)
        raise RuntimeError("reloaded silhouette-fit mesh failed topology gate")

    def split_summary(name: str) -> dict[str, float]:
        rows = [row for row in view_rows if row["split"] == name]
        return {
            "views": len(rows),
            "before_dice_median": float(np.median([row["before_dice"] for row in rows])),
            "after_dice_median": float(np.median([row["after_dice"] for row in rows])),
        }

    report = {
        "schema_version": 1,
        "stage": "baseline_blind_differentiable_silhouette_fit",
        "status": "succeeded",
        "colmap_used": False,
        "inputs": {
            "mesh": str(source),
            "mesh_sha256": file_hash(source),
            "vggt_envelope": str(envelope),
            "masks_dir": str(masks_dir),
        },
        "settings": vars(args)
        | {
            "mesh": str(source),
            "vggt_envelope": str(envelope),
            "masks_dir": str(masks_dir),
            "output": str(args.output.resolve()),
        },
        "offsets": {
            "absolute_p50": float(np.median(np.abs(offsets_np))),
            "absolute_p95": float(np.quantile(np.abs(offsets_np), 0.95)),
            "absolute_max": float(np.max(np.abs(offsets_np))),
        },
        "silhouettes": {
            "training": split_summary("training"),
            "held_out": split_summary("held_out"),
            "frames": view_rows,
        },
        "optimization": history,
        "before": before,
        "after": mesh_metrics(mesh),
        "final_reload": mesh_metrics(reloaded),
        "elapsed_seconds": time.monotonic() - started,
    }
    args.output.with_suffix(".json").write_text(
        json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
