"""Fit a bounded global mesh transform to disjoint VGGT-camera silhouettes.

This production-blind stage preserves faces exactly and accepts no COLMAP or
Pi3X input. Odd views optimize a proper rotation, translation, and anisotropic
scale; even views remain untouched until final validation.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import time

import numpy as np
from PIL import Image

from vggt_dsine_refiner.persisted_vggt import PersistedVggtRun
from vggt_dsine_refiner.vggt_carrier import warp_mask_to_model_grid

try:
    from workers.fit_carrier_to_silhouettes import camera_clip_matrix, soft_dice
except ImportError:
    from fit_carrier_to_silhouettes import camera_clip_matrix, soft_dice


def file_hash(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest().upper()


def rotation_matrix(rotation_vector):
    """Return a differentiable proper rotation from an axis-angle vector."""
    import torch

    x, y, z = rotation_vector.unbind()
    zero = torch.zeros((), dtype=rotation_vector.dtype, device=rotation_vector.device)
    skew = torch.stack(
        (
            torch.stack((zero, -z, y)),
            torch.stack((z, zero, -x)),
            torch.stack((-y, x, zero)),
        )
    )
    return torch.linalg.matrix_exp(skew)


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
    parser.add_argument("--iterations", type=int, default=300)
    parser.add_argument("--batch-views", type=int, default=4)
    parser.add_argument("--learning-rate", type=float, default=0.03)
    parser.add_argument("--maximum-rotation-degrees", type=float, default=12.0)
    parser.add_argument("--maximum-translation", type=float, default=0.025)
    parser.add_argument("--maximum-axis-scale", type=float, default=0.15)
    parser.add_argument("--transform-weight", type=float, default=0.01)
    parser.add_argument("--frame-stride", type=int, default=2)
    parser.add_argument("--training-offset", type=int, default=0)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"immutable output already exists: {args.output}")
    if (
        args.render_size < 64
        or args.iterations < 1
        or args.batch_views < 1
        or args.maximum_rotation_degrees <= 0
        or args.maximum_translation <= 0
        or not 0 < args.maximum_axis_scale < 0.5
        or args.transform_weight < 0
        or args.frame_stride < 2
        or not 0 <= args.training_offset < args.frame_stride
    ):
        raise ValueError("invalid transform-fit settings")

    import nvdiffrast.torch as dr
    import torch
    import trimesh

    started = time.monotonic()
    torch.manual_seed(83)
    source = args.mesh.resolve()
    envelope = args.vggt_envelope.resolve()
    masks_dir = args.masks_dir.resolve()
    mesh = trimesh.load(source, force="mesh", process=True)
    before = mesh_metrics(mesh)
    if not mesh.is_watertight or not mesh.is_winding_consistent:
        raise RuntimeError("source mesh failed topology gate")
    run = PersistedVggtRun.load(envelope)

    matrices, masks, frame_names, splits = [], [], [], []
    for index, frame in enumerate(run.frames):
        with Image.open(masks_dir / frame.frame_name) as image:
            source_mask = np.asarray(image.convert("L")) > 127
        mask = warp_mask_to_model_grid(
            source_mask, frame.square_pad_coords, run.model_height, run.model_width
        )
        mask = np.asarray(
            Image.fromarray(mask).resize(
                (args.render_size, args.render_size), resample=Image.Resampling.NEAREST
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
    base = torch.tensor(np.asarray(mesh.vertices), dtype=torch.float32, device=device)
    center = base.mean(dim=0)
    faces = torch.tensor(np.asarray(mesh.faces), dtype=torch.int32, device=device)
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
    raw_rotation = torch.zeros(3, device=device, requires_grad=True)
    raw_translation = torch.zeros(3, device=device, requires_grad=True)
    raw_log_scale = torch.zeros(3, device=device, requires_grad=True)
    optimizer = torch.optim.Adam(
        [raw_rotation, raw_translation, raw_log_scale], lr=args.learning_rate
    )
    max_rotation = math.radians(args.maximum_rotation_degrees)
    max_log_scale = math.log1p(args.maximum_axis_scale)

    def transform():
        rotation_vector = max_rotation * torch.tanh(raw_rotation)
        translation = args.maximum_translation * torch.tanh(raw_translation)
        log_scale = max_log_scale * torch.tanh(raw_log_scale)
        rotation = rotation_matrix(rotation_vector)
        vertices = ((base - center) * torch.exp(log_scale)) @ rotation.T
        return vertices + center + translation, rotation_vector, translation, log_scale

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
        return dr.antialias(hard, rast, clip, faces)[..., 0]

    def evaluate(indices, vertices):
        rows = []
        with torch.no_grad():
            for index in indices.tolist():
                value = float(
                    soft_dice(render(torch.tensor([index], device=device), vertices), masks_t[index : index + 1])[0]
                )
                rows.append(value)
        return rows

    before_training = evaluate(training, base)
    before_held_out = evaluate(held_out, base)
    history = []
    for iteration in range(args.iterations):
        optimizer.zero_grad(set_to_none=True)
        vertices, rotation_vector, translation, log_scale = transform()
        start = (iteration * args.batch_views) % len(training)
        batch = torch.cat((training, training))[start : start + args.batch_views]
        silhouette_loss = (1.0 - soft_dice(render(batch, vertices), masks_t[batch])).mean()
        regularization = (
            torch.mean((rotation_vector / max_rotation).square())
            + torch.mean((translation / args.maximum_translation).square())
            + torch.mean((log_scale / max_log_scale).square())
        )
        loss = silhouette_loss + args.transform_weight * regularization
        loss.backward()
        optimizer.step()
        if iteration == 0 or (iteration + 1) % 25 == 0:
            history.append(
                {
                    "iteration": iteration + 1,
                    "loss": float(loss.detach()),
                    "silhouette_loss": float(silhouette_loss.detach()),
                    "regularization": float(regularization.detach()),
                }
            )

    final_vertices, rotation_vector, translation, log_scale = transform()
    after_training = evaluate(training, final_vertices)
    after_held_out = evaluate(held_out, final_vertices)
    mesh.vertices = final_vertices.detach().cpu().numpy()
    after = mesh_metrics(mesh)
    if not mesh.is_watertight or not mesh.is_winding_consistent:
        raise RuntimeError("global transform unexpectedly broke topology")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    file_type = args.output.suffix.lstrip(".").lower()
    mesh.export(temporary, file_type=file_type)
    temporary.replace(args.output)
    reloaded = trimesh.load(args.output, force="mesh", process=True)
    final = mesh_metrics(reloaded)

    def summary(before_values, after_values):
        return {
            "views": len(before_values),
            "before_dice_median": float(np.median(before_values)),
            "after_dice_median": float(np.median(after_values)),
            "before_dice_p10": float(np.quantile(before_values, 0.1)),
            "after_dice_p10": float(np.quantile(after_values, 0.1)),
        }

    report = {
        "schema_version": 1,
        "stage": "baseline_blind_global_transform_fit",
        "status": "succeeded",
        "colmap_used": False,
        "pi3x_used": False,
        "inputs": {
            "mesh": str(source),
            "mesh_sha256": file_hash(source),
            "vggt_envelope": str(envelope),
            "masks_dir": str(masks_dir),
        },
        "settings": {key: str(value) if isinstance(value, Path) else value for key, value in vars(args).items()},
        "transform": {
            "rotation_vector_radians": rotation_vector.detach().cpu().tolist(),
            "rotation_degrees": float(torch.linalg.vector_norm(rotation_vector).detach().cpu() * 180 / math.pi),
            "translation": translation.detach().cpu().tolist(),
            "axis_scale": torch.exp(log_scale).detach().cpu().tolist(),
            "rotation_determinant": float(torch.linalg.det(rotation_matrix(rotation_vector)).detach().cpu()),
        },
        "silhouettes": {
            "training": summary(before_training, after_training),
            "held_out": summary(before_held_out, after_held_out),
        },
        "optimization": history,
        "before": before,
        "after": after,
        "final_reload": final,
        "output": str(args.output.resolve()),
        "output_sha256": file_hash(args.output),
        "elapsed_seconds": time.monotonic() - started,
    }
    args.output.with_suffix(".json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
