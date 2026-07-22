"""Reproduce the frozen Omega v1 patch17-plus-depth-patch55 STL checkpoint."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import time


PHOENIX_CARRIER_SHA256 = "185EFCE72C6D6AADD40685AA37BC061DEFCD2E6BB303A8D84D29B80125FB9B8D"
PHOENIX_DONOR_SHA256 = "3B6BC7C2C5D0DB998C68CED5D43821374D108D3F7B6AF12E41A7A51D61866CCC"
PHOENIX_NATIVE_SHA256 = "2EFBA5B916CDE8284BE42A93CBD8F3D8A8A2D8E00C9DEDB734685FFD5769DBDA"
PHOENIX_STL_SHA256 = "2CAFDD14CF556B21114BAC9785C2D6E25C559CEA4C37EDF1EDD59DEA3B80822F"


def file_hash(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest().upper()


def run(command: list[str], *, root: Path) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, cwd=root, check=True)


def validate_final(
    report_path: Path,
    expected_stl_hash: str | None,
    expected_native_hash: str | None,
) -> dict[str, object]:
    report = json.loads(report_path.read_text(encoding="utf-8"))
    final = report["final_reload"]
    failures = []
    if int(final["triangles"]) != 500_000:
        failures.append(f"triangles={final['triangles']}")
    if int(final["components"]) != 1:
        failures.append(f"components={final['components']}")
    if not final["watertight"]:
        failures.append("not watertight")
    if not final["winding_consistent"]:
        failures.append("not winding-consistent")
    if report["repair"]["meshfix_used"]:
        failures.append("MeshFix was unexpectedly used")
    actual_stl_hash = str(report["output_sha256"]).upper()
    actual_native_hash = str(report["native_output_sha256"]).upper()
    if expected_stl_hash and actual_stl_hash != expected_stl_hash.upper():
        failures.append(
            f"stl_sha256={actual_stl_hash}, expected={expected_stl_hash.upper()}"
        )
    if expected_native_hash and actual_native_hash != expected_native_hash.upper():
        failures.append(
            f"native_sha256={actual_native_hash}, expected={expected_native_hash.upper()}"
        )
    if failures:
        raise RuntimeError("Omega final gate failed: " + "; ".join(failures))
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--carrier", type=Path, required=True)
    parser.add_argument("--validated-donor-patches", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--verify-phoenix-inputs", action="store_true")
    parser.add_argument("--expected-stl-sha256")
    args = parser.parse_args()

    started = time.monotonic()
    root = Path(__file__).resolve().parents[1]
    carrier = args.carrier.resolve()
    donor = args.validated_donor_patches.resolve()
    output = args.output_dir.resolve()
    if output.exists():
        raise FileExistsError(f"immutable output already exists: {output}")
    if not carrier.is_file() or not donor.is_file():
        raise FileNotFoundError("carrier and validated donor archive must exist")
    carrier_hash, donor_hash = file_hash(carrier), file_hash(donor)
    if args.verify_phoenix_inputs:
        if carrier_hash != PHOENIX_CARRIER_SHA256:
            raise RuntimeError(f"Phoenix carrier hash mismatch: {carrier_hash}")
        if donor_hash != PHOENIX_DONOR_SHA256:
            raise RuntimeError(f"Phoenix donor hash mismatch: {donor_hash}")

    predecimated = output / "01_carrier_448k"
    attached = output / "02_patch55_attached"
    final = output / "03_final_500k"
    run(
        [
            args.python,
            "workers/export_printable_native.py",
            "--input",
            str(carrier),
            "--native-output",
            str(predecimated / "model_448k_native.ply"),
            "--output",
            str(predecimated / "model_448k_printable.stl"),
            "--target-triangles",
            "448000",
            "--target-max-extent",
            "1.0",
        ],
        root=root,
    )
    run(
        [
            args.python,
            "workers/attach_supported_tubes.py",
            "--carrier",
            str(predecimated / "model_448k_native.ply"),
            "--donor-patches",
            str(donor),
            "--output-dir",
            str(attached),
            "--patch-id",
            "55",
            "--minimum-points",
            "20",
            "--minimum-elongation",
            "4.0",
            "--minimum-soft-support",
            "0.8",
            "--maximum-gap-fraction",
            "0.035",
            "--radius-spacing-multiplier",
            "1.2",
            "--minimum-radius-fraction",
            "0.001",
            "--maximum-radius-fraction",
            "0.003",
            "--voxels-per-radius",
            "3.0",
            "--anchor-overlap-radius-multiplier",
            "5.0",
            "--anchor-target",
            "surface",
            "--anchor-mode",
            "pca_endpoints",
        ],
        root=root,
    )
    run(
        [
            args.python,
            "workers/export_printable_native.py",
            "--input",
            str(attached / "carrier_local_tubes_native.ply"),
            "--native-output",
            str(final / "model_500k_native.ply"),
            "--output",
            str(final / "model_500k_printable.stl"),
            "--target-triangles",
            "500000",
            "--target-max-extent",
            "1.0",
        ],
        root=root,
    )

    expected_native = PHOENIX_NATIVE_SHA256 if args.verify_phoenix_inputs else None
    final_report = validate_final(
        final / "model_500k_printable.json",
        args.expected_stl_sha256,
        expected_native,
    )
    manifest = {
        "schema_version": 1,
        "stage": "omega_workerv1_checkpoint",
        "status": "succeeded",
        "colmap_used": False,
        "inputs": {
            "carrier": str(carrier),
            "carrier_sha256": carrier_hash,
            "validated_donor_patches": str(donor),
            "validated_donor_patches_sha256": donor_hash,
        },
        "settings": {
            "carrier_predecimation_faces": 448_000,
            "patch_id": 55,
            "radius_spacing_multiplier": 1.2,
            "anchor_mode": "pca_endpoints",
            "anchor_overlap_radius_multiplier": 5.0,
            "final_faces": 500_000,
        },
        "output": final_report["output"],
        "output_sha256": final_report["output_sha256"],
        "native_output": final_report["native_output"],
        "native_output_sha256": final_report["native_output_sha256"],
        "historical_phoenix_stl_sha256": PHOENIX_STL_SHA256,
        "stl_byte_hash_note": (
            "Binary STL facet serialization order may vary; native PLY hash is the "
            "deterministic Phoenix geometry identity."
        ),
        "final_reload": final_report["final_reload"],
        "elapsed_seconds": time.monotonic() - started,
    }
    (output / "omega_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
