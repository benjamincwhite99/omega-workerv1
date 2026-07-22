# Omega Worker v1

Omega Worker v1 freezes the clean ReconViaGen-first, no-COLMAP production route
that produced the preferred Phoenix STL checkpoint before later experimental
branches changed direction.

This repository is deliberately a preservation baseline. New reconstruction
research should happen elsewhere and be compared against Omega v1 before it is
allowed to replace it.

## Preserved result

The verified printable produced by this route is:

`recon_clean_patch17_depthpatch55_endpoints_final500k_20260721_001/model_500k_printable.stl`

- SHA-256: `2CAFDD14CF556B21114BAC9785C2D6E25C559CEA4C37EDF1EDD59DEA3B80822F`
- native geometry SHA-256:
  `2EFBA5B916CDE8284BE42A93CBD8F3D8A8A2D8E00C9DEDB734685FFD5769DBDA`
- exactly 500,000 triangles and 249,838 vertices
- one component, watertight, winding-consistent
- MeshFix not used
- silhouette IoU median: `0.874375` selection / `0.869585` held out
- symmetric HQ error: `1.066241%`
- candidate-to-HQ p95: `2.392730%`
- HQ-to-candidate p95: `3.777317%`

The classical `0.2042%` HQ control remains substantially better. Omega v1 is
preserved because it is the preferred clean-surface worker checkpoint, not
because the no-COLMAP parity objective is complete.

## Production contract

- Input remains one ordinary phone video.
- ReconViaGen supplies the clean topology prior.
- VGGT cameras, depths, masks, photometric evidence, DA3, and MapAnything may
  contribute production evidence.
- COLMAP and Pi3X geometry, cameras, tracks, matches, and depth maps are
  forbidden in production.
- The immutable HQ mesh and its cameras are evaluation-only.
- Scale is selected from original-video silhouettes, not the HQ ruler.

## Exact checkpoint reproduction

The frozen final worker takes two production-only checkpoint inputs:

1. clean patch17 native carrier, SHA-256
   `185EFCE72C6D6AADD40685AA37BC061DEFCD2E6BB303A8D84D29B80125FB9B8D`;
2. disjoint even-depth-validated donor archive, SHA-256
   `3B6BC7C2C5D0DB998C68CED5D43821374D108D3F7B6AF12E41A7A51D61866CCC`.

On the original Windows/WSL host:

```powershell
Set-Location 'C:\Users\Ben\Desktop\3d Model Pipeline Worker\omega-workerv1'
.\scripts\run-phoenix-checkpoint.ps1
```

Or run the portable Python entrypoint inside WSL:

```bash
export PYTHONPATH=src
/home/ben/aiworker/.venv/bin/python workers/run_omega_checkpoint.py \
  --carrier /path/to/model_500k_native.ply \
  --validated-donor-patches /path/to/validated_depth_donor_patches.npz \
  --output-dir artifacts/omega-v1-run
```

The runner refuses to overwrite an output directory. It predecimates the clean
carrier to 448,000 faces, attaches validated patch 55 with two exact-surface PCA
endpoint anchors and five-radius overlap, trims the resulting 500,052 faces to
exactly 500,000, and verifies topology, MeshFix use, and optional hashes.

The native PLY hash is the deterministic geometry identity. A freshly exported
binary STL can have a different byte hash because facet serialization order is
not stable, even when native geometry, normalized surface, triangle count,
area, volume, and topology are identical. The manifest records both the fresh
STL hash and the historical archival STL hash.

## Environment

For the checkpoint runner:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[geometry,dev]'
```

The full upstream ReconViaGen proposal stage additionally needs a compatible
ReconViaGen checkout, model weights, CUDA PyTorch, and its model-specific
dependencies. The original RTX 5070 Ti host used:

- WSL distribution: `Ubuntu-24.04`
- geometry runtime: `/home/ben/aiworker/.venv/bin/python`
- ReconViaGen SM120 runtime: `/home/ben/.venvs/reconviagen-sm120/bin/python`
- ReconViaGen source: `/home/ben/reconviagen`
- cached model: `Stable-X/trellis-vggt-v0-2`, snapshot
  `647659a5ad5fbf67e22793e7b5e2cee4b30c5d13`

See [Reproduction guide](docs/REPRODUCTION.md) and
[Artifact lineage](docs/LINEAGE.md) for the complete route and safety gates.

## Repository policy

Generated meshes, videos, arrays, weights, environments, and caches are not
committed. Every preserved artifact is identified by path, manifest, and hash.
Future improvements should publish their own immutable run IDs and compare:

- exact-500K topology and printability;
- full selection and held-out silhouette medians and p10;
- matched X/Y/Z clay renders;
- symmetric HQ error and both directional p95 tails;
- production lineage proving no evaluation leakage.
