"""Apply a fixed object-centered scale calibration without changing topology."""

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


def scale_vertices(
    vertices: np.ndarray, scale: float, *, origin: np.ndarray
) -> np.ndarray:
    if not 0.5 <= scale <= 1.5:
        raise ValueError("scale must be in [0.5, 1.5]")
    vertices = np.asarray(vertices, dtype=np.float64)
    origin = np.asarray(origin, dtype=np.float64)
    if origin.shape != (3,):
        raise ValueError("origin must have shape (3,)")
    return origin + scale * (vertices - origin)


def scale_principal_axis(
    vertices: np.ndarray, scale: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    if not 0.5 <= scale <= 1.5:
        raise ValueError("scale must be in [0.5, 1.5]")
    vertices = np.asarray(vertices, dtype=np.float64)
    origin = vertices.mean(axis=0)
    centered = vertices - origin
    values, vectors = np.linalg.eigh(centered.T @ centered / len(centered))
    axis = vectors[:, int(np.argmax(values))]
    projected = centered @ axis
    scaled = vertices + (scale - 1.0) * projected[:, None] * axis[None, :]
    return scaled, origin, axis


def metrics(mesh) -> dict[str, object]:
    return {
        "vertices": int(len(mesh.vertices)),
        "triangles": int(len(mesh.faces)),
        "watertight": bool(mesh.is_watertight),
        "winding_consistent": bool(mesh.is_winding_consistent),
        "components": int(mesh.body_count),
        "area": float(mesh.area),
        "volume": float(mesh.volume),
        "extents": [float(value) for value in mesh.extents],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--scale", type=float)
    group.add_argument("--principal-axis-scale", type=float)
    args = parser.parse_args()

    import trimesh

    source = args.input.resolve()
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError(f"immutable output already exists: {output}")
    mesh = trimesh.load(source, force="mesh", process=True)
    before = metrics(mesh)
    if not mesh.is_watertight or not mesh.is_winding_consistent:
        raise RuntimeError("source mesh failed topology gate")
    principal_axis = None
    if args.principal_axis_scale is not None:
        vertices, origin, principal_axis = scale_principal_axis(
            mesh.vertices, args.principal_axis_scale
        )
        mesh.vertices = vertices
        applied_scale = args.principal_axis_scale
        mode = "largest_principal_axis"
    else:
        origin = np.asarray(mesh.bounds, dtype=np.float64).mean(axis=0)
        assert args.scale is not None
        mesh.vertices = scale_vertices(mesh.vertices, args.scale, origin=origin)
        applied_scale = args.scale
        mode = "isotropic"
    after = metrics(mesh)
    if not mesh.is_watertight or not mesh.is_winding_consistent:
        raise RuntimeError("scaling unexpectedly broke topology")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    file_type = {".stl": "stl", ".ply": "ply"}.get(output.suffix.lower())
    if file_type is None:
        raise ValueError("output suffix must be .stl or .ply")
    mesh.export(temporary, file_type=file_type)
    temporary.replace(output)
    reloaded = trimesh.load(output, force="mesh", process=True)
    final = metrics(reloaded)
    if not reloaded.is_watertight or not reloaded.is_winding_consistent:
        output.unlink(missing_ok=True)
        raise RuntimeError("reloaded scaled mesh failed topology gate")
    report = {
        "schema_version": 1,
        "stage": "fixed_object_scale_calibration",
        "status": "succeeded",
        "input": str(source),
        "input_sha256": file_hash(source),
        "output": str(output),
        "output_sha256": file_hash(output),
        "settings": {
            "mode": mode,
            "scale": applied_scale,
            "origin": origin.tolist(),
            "principal_axis": principal_axis.tolist() if principal_axis is not None else None,
        },
        "before": before,
        "after": after,
        "final_reload": final,
    }
    output.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
