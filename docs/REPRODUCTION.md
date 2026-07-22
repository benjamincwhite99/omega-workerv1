# Reproduction guide

## A. Reproduce the final worker from verified checkpoints

Use `workers/run_omega_checkpoint.py`. For the original Phoenix artifacts, pass
`--verify-phoenix-inputs`; the runner checks both input hashes and requires the
final native geometry hash to equal `2EFB...DBDA`. The historical archived STL
is `2CAF...22F`; a fresh binary STL serialization may order facets differently.

```bash
cd /path/to/omega-workerv1
export PYTHONPATH=src
PY=/home/ben/aiworker/.venv/bin/python

$PY workers/run_omega_checkpoint.py \
  --carrier /path/to/recon_clean_patch76_newdonor_patch17_final500k_20260721_001/model_500k_native.ply \
  --validated-donor-patches /path/to/depth_donor_masked_vs_clean_patch17_evenvalidated_s2_c2_f050_20260721_001/validated_depth_donor_patches.npz \
  --output-dir artifacts/omega-phoenix-v1 \
  --verify-phoenix-inputs
```

Expected critical intermediate geometry:

- predecimated carrier: 448,000 faces;
- attached union: 500,052 faces;
- final: exactly 500,000 faces, 249,838 vertices, one component, watertight,
  winding-consistent, MeshFix false.

## B. Produce upstream ReconViaGen proposals

`workers/run_reconviagen_vggt_selected.py` selects views only from persisted
VGGT camera coverage. The original accepted proposal used seed 0 and the cached
`Stable-X/trellis-vggt-v0-2` checkpoint. The RTX 5070 Ti environment required
the SM120-safe runtime and the ReconViaGen checkout on `PYTHONPATH`.

The accepted route used the unmasked seed-0 largest component as the clean
carrier and the filtered masked seed-0 proposal as a local topology donor. The
masked proposal excluded production-blind outlier frames 19, 20, 24, and 48.

Exact historical commands and rejected-route evidence are preserved in:

- `EMERGENCY-RESUME-NO-COLMAP-RECONVIAGEN-2026-07-21.md`;
- `STL-QUALITY-TUNING-2026-07-20.md`;
- `SELECTIVE-VGGT-DA3-ROUTE-FINDINGS-2026-07-20.md`;
- `MAPANYTHING-ROUTE-FINDINGS-2026-07-20.md`.

## C. Validation

```bash
export PYTHONPATH=src
ruff check src tests workers
python -m pytest -q
```

For every produced candidate, independently verify:

1. exact 500,000 triangles after STL reload;
2. one component;
3. watertight and winding-consistent;
4. MeshFix was not unexpectedly used;
5. scale-1 full alternating silhouettes, including p10;
6. matched X/Y/Z clay renders;
7. HQ evaluation only after production is frozen.

## D. Comparing future workers

Do not replace Omega v1 for a tiny scalar improvement. A successor must preserve
or improve visual surface cleanliness, thin framework, both silhouette splits,
both directional p95 tails, topology, and runtime. Any use of HQ geometry or
cameras before final evaluation invalidates the candidate.
