# Emergency Resume: No-COLMAP ReconViaGen STL Quality Work

> Historical note: this handoff was captured before the patch55 exact-500K
> export completed. Omega Worker v1 subsequently completed and verified that
> export as SHA-256 `2CAFDD14CF556B21114BAC9785C2D6E25C559CEA4C37EDF1EDD59DEA3B80822F`.
> Use the repository README and `docs/REPRODUCTION.md` as the current runbook;
> retain this file as the detailed pre-completion experiment record.

Snapshot time: 2026-07-21, approximately 13:10 America/New_York.

This document is an emergency, power-loss-safe handoff for the Phoenix
one-phone-video reconstruction work. It records the objective, boundaries,
environments, artifacts, metrics, rejected experiments, current unfinished
experiment, and the safest next actions. It is intentionally standalone.

## Immediate resume summary

Repository root:

`C:\Users\Ben\Desktop\3d Model Pipeline Worker\vggt-dsine-refiner`

The objective is still active:

> Reach the surface and structural quality of the immutable classical COLMAP
> HQ 500K Phoenix control from one ordinary phone video, without using COLMAP
> or Pi3X anywhere in the production reconstruction path.

COLMAP geometry and cameras may be read only by the final evaluation ruler.
They must never select donors, align production geometry, determine scale,
create topology, or modify a production candidate.

The current strategic direction is ReconViaGen-first:

1. keep the clean, watertight ReconViaGen seed-0 topology;
2. fit its broad shape toward the production-only photometric + DA3 +
   MapAnything consensus surface;
3. recover thin missing structure using separately selected and held-out
   validated ReconViaGen donor patches;
4. keep scale at the value independently chosen by the original video
   silhouettes;
5. export exactly 500,000 triangles and then use the immutable HQ mesh only as
   an evaluation ruler.

The best scale-1 clean printable at this snapshot is:

`artifacts/phoenix/fresh_video_run_v2/recon_clean_patch76_newdonor_patch17_final500k_20260721_001/model_500k_printable.stl`

- SHA-256: `9EBE1C84C8B76A54CBBFDA2F531985B6967D78014D0A63CE2DCBD361A3D1C681`
- exactly 500,000 triangles
- 249,884 vertices
- one component
- watertight and winding-consistent
- MeshFix was not used
- silhouette IoU medians: `0.874551` selection / `0.869823` held out
- silhouette p10: `0.809243` selection / `0.720081` held out
- symmetric HQ error: `1.067119%`
- candidate-to-HQ p95: `2.401191%`
- HQ-to-candidate p95: `3.779278%`

The best balanced rough-carrier checkpoint remains:

`artifacts/phoenix/fresh_video_run_v2/consensus_photo_da3_map_lowfreq_a0005_s5_final500k_20260721_001/model_500k_printable.stl`

- SHA-256: `E113B00D605FE63B527E28FC122B24CC973FDC08FA45CA5955743424BD1E12CD`
- symmetric HQ error: `1.045444%`
- candidate-to-HQ p95: `2.677025%`
- HQ-to-candidate p95: `3.320924%`
- exact 500K, one component, watertight, winding-consistent

The clean ReconViaGen branch is visibly much smoother. The rough consensus
branch still has better global coverage. Neither reaches HQ parity.

## Exact unfinished resume point

The newest unfinished experiment is disjoint VGGT-depth patch 55 attached to
the clean patch-17 carrier using two PCA endpoint anchors.

The 500K-source attachment was successful:

`artifacts/phoenix/fresh_video_run_v2/recon_clean_patch17_depthpatch55_surface_endpoints_overlap5_20260721_001/carrier_local_tubes_native.ply`

- input carrier: clean patch-17 exact-500K native mesh
- selected donor patch: 55
- donor points: 613
- radius: `0.0007761914201227598`
- endpoint anchor gaps: approximately `0.000515` and `0.000540`
- result: 552,054 triangles, 275,865 vertices
- one component, watertight, winding-consistent
- scale-1 silhouette median: `0.874379` selection / `0.869863` held out
- HQ symmetric error before exact-500K export: `1.065863%`
- candidate-to-HQ p95: `2.404298%`
- HQ-to-candidate p95: `3.777051%`

This is a small genuine mean/coverage improvement over clean patch 17, but its
candidate-side p95 is slightly worse and the mesh has not yet survived the
final exact-500K export gate.

To preserve the thin addition during export, the carrier was pre-decimated to
448,000 faces and patch 55 was reattached:

`artifacts/phoenix/fresh_video_run_v2/recon_clean_patch17_pre448k_depthpatch55_endpoints_20260721_001/carrier_local_tubes_native.ply`

This mesh is the first thing to inspect after a restart:

- exactly 500,052 triangles before the final trim
- 249,864 vertices
- one component
- watertight
- winding-consistent
- output report exists and says `status: succeeded`
- production report says `colmap_used: false`

Only 52 faces need to be removed to reach exact 500K. Do not regenerate this
mesh unless its report or hash/integrity check fails.

## First five minutes after power returns

1. Open PowerShell in the repository root.
2. Confirm no reconstruction process is still running.
3. Confirm the 500,052-face patch-55 artifact and report exist.
4. Check whether a later exact-500K directory was completed after this
   snapshot. Never overwrite an existing immutable output.
5. If no later output exists, export the 500,052-face mesh to exact 500K.
6. Run topology, hash, silhouette, clay, and HQ evaluation gates.

Useful read-only PowerShell checks:

```powershell
Set-Location 'C:\Users\Ben\Desktop\3d Model Pipeline Worker\vggt-dsine-refiner'

Get-Process -Name python,wsl -ErrorAction SilentlyContinue |
  Select-Object Id, ProcessName, CPU, StartTime, Path

Get-ChildItem artifacts\phoenix\fresh_video_run_v2 -Directory |
  Sort-Object LastWriteTime -Descending |
  Select-Object -First 20 Name, LastWriteTime

Get-Content artifacts\phoenix\fresh_video_run_v2\recon_clean_patch17_pre448k_depthpatch55_endpoints_20260721_001\report.json
```

Before running anything, also inspect:

```powershell
git status --short
```

The worktree is deliberately dirty and contains shared user/agent work. Do not
reset, clean, discard, stage, or commit unrelated files.

## Recommended exact-500K continuation

Use a new immutable output directory. If the suggested directory already
exists, inspect it rather than overwriting it.

```powershell
wsl.exe -d Ubuntu-24.04 -- bash -lc "
set -euo pipefail
cd '/mnt/c/Users/Ben/Desktop/3d Model Pipeline Worker/vggt-dsine-refiner'
export PYTHONPATH=src
PY=/home/ben/aiworker/.venv/bin/python

\$PY workers/export_printable_native.py \
  --input artifacts/phoenix/fresh_video_run_v2/recon_clean_patch17_pre448k_depthpatch55_endpoints_20260721_001/carrier_local_tubes_native.ply \
  --native-output artifacts/phoenix/fresh_video_run_v2/recon_clean_patch17_pre448k_depthpatch55_endpoints_final500k_20260721_001/model_500k_native.ply \
  --output artifacts/phoenix/fresh_video_run_v2/recon_clean_patch17_pre448k_depthpatch55_endpoints_final500k_20260721_001/model_500k_printable.stl \
  --target-triangles 500000 \
  --target-max-extent 1.0
"
```

Then independently verify the STL hash and integrity. A successful command is
not enough. Confirm:

- triangle count exactly 500,000;
- one connected component;
- watertight;
- winding-consistent;
- no unexpected MeshFix;
- output SHA-256 recorded and independently rechecked.

## Evaluation-only HQ command template

This step is permitted only after production geometry is complete. It uses
COLMAP cameras and the HQ mesh strictly as a ruler.

Correct baseline mesh:

`C:\Users\Ben\Desktop\3d Model Pipeline Worker\jobs-ai\stage2-phoenix-core-v1-20260715\stage2\runs\phoenix-core-hq500k-v1\exports\model_hq.glb`

Correct reference sparse model:

`C:\Users\Ben\Desktop\3d Model Pipeline Worker\jobs-ai\stage2-phoenix-core-v1-20260715\sfm\sparse\0`

Do not use `model_normalized.stl` as the baseline for `compare_surface.py`.
That file is in print-normalized coordinates and produces meaningless errors.

```powershell
wsl.exe -d Ubuntu-24.04 -- bash -lc "
set -euo pipefail
cd '/mnt/c/Users/Ben/Desktop/3d Model Pipeline Worker/vggt-dsine-refiner'
export PYTHONPATH=src
PY=/home/ben/photo3d-pipeline/.venv/bin/python

\$PY workers/compare_surface.py \
  --envelope artifacts/phoenix/fresh_video_run_v2/vggt_envelope \
  --reference-model '/mnt/c/Users/Ben/Desktop/3d Model Pipeline Worker/jobs-ai/stage2-phoenix-core-v1-20260715/sfm/sparse/0' \
  --candidate artifacts/phoenix/fresh_video_run_v2/recon_clean_patch17_pre448k_depthpatch55_endpoints_final500k_20260721_001/model_500k_native.ply \
  --baseline '/mnt/c/Users/Ben/Desktop/3d Model Pipeline Worker/jobs-ai/stage2-phoenix-core-v1-20260715/stage2/runs/phoenix-core-hq500k-v1/exports/model_hq.glb' \
  --output-dir artifacts/phoenix/fresh_video_run_v2/evaluation/recon_clean_patch17_pre448k_depthpatch55_endpoints_final500k_hq_strict_20260721_001 \
  --samples 200000 \
  --frame-map artifacts/phoenix/fresh_video_run_v2/evaluation/frame_map_strict.json
"
```

Keep production scale at 1.0 unless a fresh silhouette sweep selects something
else on the untouched split. Do not add `--principal-axis-scale 0.94` merely
because it improves the HQ number.

## Production scale and silhouette gate

The original input masks and persisted VGGT cameras independently select scale
1.0 for the current carrier family. The previous 0.94 principal-axis shrink
substantially improves HQ ruler numbers but damages held-out silhouettes.

This is the most important evaluation trap in the workspace.

The 0.94 HQ-targeted checkpoint:

`artifacts/phoenix/fresh_video_run_v2/carrier472600_attach_silhouette76_depth89_m080_pca094_final500k_20260721_001/model_500k_printable.stl`

- SHA-256: `4B2CC44782E87749FCEF825140CF0B5A64D2EB491D37C3D744E99CCEBB2DE9A5`
- symmetric HQ error: `0.911220%`
- candidate-to-HQ p95: `1.903913%`
- HQ-to-candidate p95: `3.155430%`
- exact 500K, watertight, one component

However, its favorable number depends on the 0.94 axis calibration. The raw
combined candidate has good silhouettes at scale 1.0, while the calibrated
mesh's held-out silhouette score falls sharply. Therefore this artifact is an
HQ-targeted diagnostic checkpoint, not proof of production-valid progress.

For any new candidate, run a full-resolution scale-1 silhouette check before
promotion. Use alternating selection and held-out frames and record medians
and p10 values. A mean or median improvement that destroys the worst views is
not a win.

## Why ReconViaGen became the primary route

The earlier VGGT/DA3/MapAnything carrier is metrically useful but visibly
grainy. Repeated scalar normal displacement, smoothing, silhouette carving,
and direct photometric optimization reached diminishing returns because the
fixed topology cannot create the missing internal framework.

ReconViaGen seed 0 supplies:

- a much smoother, watertight surface;
- the main dish/perch framework;
- plausible broad semantic structure;
- topology that can accept local manifold-union additions.

Its direct geometry is less accurate than the rough consensus, so it is not
used unchanged. The successful direction was reversed: keep ReconViaGen's
clean topology and solve a screened three-dimensional displacement field
toward the production-only consensus surface.

Selected clean vector fit:

`artifacts/phoenix/fresh_video_run_v2/recon_clean_vectorfit_d012_l5_m005_20260721_001/model_native.ply`

Key worker:

`workers/fit_clean_topology_to_surface.py`

Selected settings:

- maximum displacement: `0.012`
- smoothness weight: `5`
- magnitude weight: `0.05`
- no COLMAP, Pi3X, HQ, or evaluation-camera input

Patch 76 was then attached using silhouette evidence, creating the first clean
surface checkpoint. A second donor rescore against that clean carrier selected
patch 17, which is the current verified scale-1 printable.

## ReconViaGen generation history

Worker:

`workers/run_reconviagen_vggt_selected.py`

Model snapshot:

`/home/ben/.cache/huggingface/hub/models--Stable-X--trellis-vggt-v0-2/snapshots/647659a5ad5fbf67e22793e7b5e2cee4b30c5d13`

Source checkout:

`/home/ben/reconviagen`

SM120 environment:

`/home/ben/.venvs/reconviagen-sm120`

The SM120 runtime needs the backend split documented in the tuning report:

- `XFORMERS_DISABLED=1` for the dense path;
- dense attention through SDPA;
- sparse attention through xFormers;
- ReconViaGen source and its bundled VGGT wheel on `PYTHONPATH`.

Do not reinstall dependencies during an emergency resume. Seed 0 and seed 1
already exist.

Seed 0 unmasked proposal:

`artifacts/phoenix/fresh_video_run_v2/reconviagen_vggtfps12_s0_20260721_001/model_raw.ply`

- clean proposal
- 402,244 triangles before largest-component selection
- five components
- largest selected component is watertight
- direct shape is simplified but visually clean

Seed 1:

`artifacts/phoenix/fresh_video_run_v2/reconviagen_vggtfps12_s1_20260721_001/model_raw.ply`

- SHA-256: `3460A5155F67ED325DEFCF4F1B05FC15797DEE1791F91A73F647323BDD9A45DF`
- 431,604 triangles
- watertight but 15 components
- total generation time: 83.30 seconds
- held-out silhouette IoU median: only `0.624511`
- rejected before HQ scoring

Masked seed 0 had better talons, feathers, grip, and dish anatomy but also open
gaps and hallucinated struts. It is retained as a local topology donor rather
than used as the full carrier.

Filtered masked donor:

`artifacts/phoenix/fresh_video_run_v2/reconviagen_vggtfps12_masked_filtered_s0_20260721_001/model_raw.ply`

Production-blind outlier frames 19, 20, 24, and 48 were excluded before this
generation.

## Thin-topology recovery completed so far

### Silhouette donor patch 76

`workers/select_silhouette_donor_patches.py` uses persisted VGGT cameras and
input masks. Odd frames select; even frames remain untouched for validation.

Patch 76 was the only credible first-pass structural addition:

- passed local manifold-union topology;
- improved selection and held-out silhouette medians;
- showed no dangling filament in X/Y/Z clay;
- retained watertight one-component output.

Patch 13 was rejected because clay exposed a dangling filament. Patches 9 and
14 failed topology. Patch 100 slightly regressed held-out silhouettes. Patch
154 was inert. Later relaxed patches 39 and 69 were neutral.

### Clean-carrier silhouette patch 17

The filtered masked donor was rescored against the clean patch-76 carrier.
Patch 17 was the only candidate that improved all silhouette summaries without
visible clay damage.

This produced the current verified scale-1 clean printable with hash
`9EBE...C681` listed at the top of this document.

Greedy additions 41, 73, 70, and 78 were rejected. Patch 17+41 raised the
held-out median slightly but regressed symmetric error, candidate p95, and
held-out p10 after exact-500K export.

### Depth-supported patches

`workers/select_depth_supported_donor_patches.py` selects against odd-frame
VGGT depth/confidence. `workers/validate_depth_supported_donor_patches.py`
rechecks exact face identities using disjoint even frames.

On the rough carrier, patch 89 was the only useful interior addition. Export
ordering mattered: pre-decimate the carrier, attach patches, then trim only a
small number of faces.

On the clean patch-17 carrier, the latest even-validated donor contains patches
51, 55, and 73 after thin screening:

`artifacts/phoenix/fresh_video_run_v2/depth_donor_masked_vs_clean_patch17_evenvalidated_s2_c2_f050_20260721_001/validated_depth_donor_patches.npz`

- patch 73 attached but regressed symmetric error;
- patch 51 could not reach a watertight manifold union within bounded overlap;
- patch 55 succeeded only after using two PCA endpoint anchors and bounded
  surface overlap;
- patch 55 is the current unfinished exact-500K experiment.

## Other implemented production-only evidence

### Three-model normal consensus

Worker:

`workers/transfer_consensus_evidence_to_carrier.py`

Sources:

- strong photometric VGGT evidence;
- DA3 points and normals;
- camera-aligned MapAnything points and normals.

Selected settings:

- two of three models must agree;
- agreement interval: `0.0005`;
- maximum displacement: `0.00075`;
- five graph-smoothing passes.

It moved 51,461 of 249,610 carrier vertices and produced the balanced
`E113...E12CD` checkpoint.

Strict three-of-three consensus was too sparse and was rejected.

### Optical-flow triangulation

Worker:

`workers/triangulate_optical_flow_evidence.py`

It uses DIS forward/backward optical flow, persisted VGGT cameras, masks, and
VGGT depth/confidence filtering. It retained 10,535 oriented points from 47
pairs. Adding it as a fourth normal-consensus vote slightly improved coverage
but regressed the other HQ metrics.

The optical-flow cloud was later tested as an open topology donor. Strict
repeat-view selection found no faces. Relaxed patches 8, 12, 15, and 24 all
failed final manifold union. Preserve the evidence cloud; do not promote the
current optical-flow meshes.

### Differentiable fitting

Workers:

- `workers/fit_carrier_to_silhouettes.py`
- `workers/fit_carrier_photometric_multiview.py`

Silhouette-only fitting barely moved the clean mesh and slightly worsened its
held-out split. Aggressive photometric fitting improved training views but
worsened held-out photometric error from about `0.4700` to `0.4788` and
inflated area. These branches were rejected.

The useful lesson is that the clean carrier should receive bounded structural
and low-frequency corrections, not unconstrained per-vertex photometric
optimization.

### Screened ReconViaGen guidance onto the rough carrier

Worker:

`workers/screened_surface_guidance.py`

Guiding the rough consensus toward ReconViaGen improved symmetric HQ error
slightly, but worsened both p95 tails and retained the original carrier's
grain. This confirmed that transferring ReconViaGen onto a rough carrier is
the wrong direction. Keep clean ReconViaGen topology instead.

## Rejected or invalid routes

Do not repeat these without a materially new hypothesis:

- direct global Poisson or uniform binary-SDF reconstruction: grainy/coarse;
- strict three-model consensus: too sparse;
- four-model consensus with optical flow: worse overall tradeoff;
- silhouette hull carving: deleted real thin framework;
- direct raw photometric surface: spiky and unprintable;
- aggressive photometric mesh fitting: training overfit;
- direct masked ReconViaGen replacement: gaps, extra components, hallucinated
  structure;
- ReconViaGen seed 1: poor held-out silhouettes;
- optical-flow alpha-surface patches: no topology-safe union;
- greedy donor patch accumulation: small median gains but worse p10/HQ tails;
- 0.94 principal-axis scale as a production answer: rejected by video
  silhouettes;
- using the print-normalized STL as `compare_surface.py` baseline: coordinate
  mismatch and meaningless approximately 125% errors.

## Immutable classical controls

These are evaluation controls only and are forbidden production inputs.

Immutable HQ native mesh:

`C:\Users\Ben\Desktop\3d Model Pipeline Worker\jobs-ai\stage2-phoenix-core-v1-20260715\stage2\runs\phoenix-core-hq500k-v1\exports\model_hq.glb`

Fresh isolated classical printable:

`C:\Users\Ben\Desktop\3d Model Pipeline Worker\jobs-ai\phoenix-clean-hq500k-v1\stage2\runs\phoenix-clean-hq500k-v1\exports\model_normalized.stl`

- SHA-256: `479A5D69A308AFA12A7B851F7090B37E5383A1589E3F4AFA156AE7CBFAD82978`
- exactly 500,000 triangles
- one component, watertight, winding-consistent
- symmetric error to immutable HQ: `0.2042%`
- candidate-to-HQ p95: `0.3544%`
- HQ-to-candidate p95: `0.5751%`
- visually near-identical to the immutable control

This proves the target is achievable with COLMAP, not that the no-COLMAP goal
is complete.

## Runtime measurements

Measured Phoenix stages on this host:

- VGGT: about 44 seconds;
- DA3: about 10 seconds;
- MapAnything evidence: about 58 seconds;
- photometric evidence: about 48 seconds for the reduced selected route;
- one ReconViaGen seed: about 83 seconds including a 51-second model load;
- most local attachment, silhouette, and export stages: seconds each.

A single-seed production route should land near 7-12 minutes including video
extraction, masks, environment startup, and exact-500K packaging. A three-seed
ensemble with model reload per seed is estimated at 9-15 minutes. The full
route is not yet wired into one certified start-to-finish command.

## Environments and WSL paths

WSL distribution:

`Ubuntu-24.04`

WSL VHDX location:

`C:\Users\Ben\AppData\Local\wsl\{3810d5f2-c2c8-44b5-85d4-136700f8b402}\ext4.vhdx`

Important interpreters:

- Open3D, trimesh, CUDA Torch, OpenCV, nvdiffrast:
  `/home/ben/aiworker/.venv/bin/python`
- pycolmap for evaluation-only `compare_surface.py`:
  `/home/ben/photo3d-pipeline/.venv/bin/python`
- ReconViaGen SM120 runtime:
  `/home/ben/.venvs/reconviagen-sm120/bin/python`
- Ruff:
  `/home/ben/.venvs/reconviagen-sm120/bin/ruff`

Set `PYTHONPATH=src` for repository workers. ReconViaGen generation additionally
needs `/home/ben/reconviagen` and its bundled wheel paths.

Non-elevated WSL commands may run as a sandbox Windows account and appear to
have no distro. Use the real Windows user context when required. Do not assume
the WSL installation is missing merely because a sandboxed probe cannot see
it.

## Code added or materially used

Primary workers:

- `workers/run_reconviagen_vggt_selected.py`
- `workers/align_mesh_to_carrier.py`
- `workers/select_largest_mesh_component.py`
- `workers/fit_clean_topology_to_surface.py`
- `workers/screened_surface_guidance.py`
- `workers/select_silhouette_donor_patches.py`
- `workers/select_depth_supported_donor_patches.py`
- `workers/validate_depth_supported_donor_patches.py`
- `workers/attach_supported_tubes.py`
- `workers/transfer_consensus_evidence_to_carrier.py`
- `workers/triangulate_optical_flow_evidence.py`
- `workers/fit_carrier_to_silhouettes.py`
- `workers/fit_carrier_photometric_multiview.py`
- `workers/calibrate_scale_from_silhouettes.py`
- `workers/render_clay_orthographic.py`
- `workers/export_printable_native.py`
- `workers/compare_surface.py`

Supporting route documentation:

- `docs/STL-QUALITY-TUNING-2026-07-20.md`
- `docs/SELECTIVE-VGGT-DA3-ROUTE-FINDINGS-2026-07-20.md`
- `docs/MAPANYTHING-ROUTE-FINDINGS-2026-07-20.md`

The emergency handoff does not supersede their detailed experiment tables;
it identifies the current checkpoint and resume order.

## Validation state

At the last full validation before the later donor-patch work:

- Ruff was clean across `src`, `tests`, and `workers`;
- Pytest reported `68 passed`.

Additional workers and tests appeared afterward, so rerun the full suite after
the patch-55 exact-500K experiment is safely packaged. Use the repository's
qualified Ruff/Python environments rather than bare Windows `python` or `py`.

Suggested WSL validation:

```bash
cd '/mnt/c/Users/Ben/Desktop/3d Model Pipeline Worker/vggt-dsine-refiner'
export PYTHONPATH=src
/home/ben/.venvs/reconviagen-sm120/bin/ruff check src tests workers
/home/ben/aiworker/.venv/bin/python -m pytest -q
```

If the full suite fails only because one environment lacks a specialized
dependency, run tests with the owning repository-qualified interpreter and
record the exact split. Do not silently skip failures.

## Promotion rules

A candidate may replace the clean patch-17 checkpoint only if all applicable
gates pass:

1. production lineage contains no COLMAP or Pi3X geometry, cameras, alignment,
   donor selection, or scaling;
2. scale is independently supported by original-video silhouettes;
3. held-out silhouette median does not regress materially;
4. held-out p10 does not hide a severe bad-view regression;
5. candidate and reverse HQ p95 tails are both recorded;
6. matched X/Y/Z clay is at least as smooth and shows no spike, blob, balloon,
   dangling filament, fused opening, or lost framework;
7. exactly 500,000 triangles after reload;
8. one component, watertight, winding-consistent;
9. independently rechecked SHA-256;
10. the improvement survives final export rather than existing only in a raw
    pre-decimation mesh.

Do not promote a lower symmetric number alone.

## Recommended next experiments after patch 55

Run these in order and stop early when a gate fails:

1. Finish the pre-448K patch-55 mesh to exact 500K by trimming only 52 faces.
2. Verify topology and hash after reload.
3. Run full-resolution scale-1 alternating silhouettes.
4. Render matched X/Y/Z clay against clean patch 17.
5. Run the evaluation-only HQ comparison.
6. Promote patch 55 only if its small raw gain survives all final gates.
7. If patch 55 is erased or worsens a tail, retain patch 17 and do not widen
   the tube merely to force a metric gain.
8. Investigate a clean-topology ensemble only after the current validated
   donor branch is resolved. Seed 1 is already rejected; new seeds need early
   held-out silhouette screening before alignment or HQ work.
9. Continue MapAnything as evidence, not as a standalone surface. It remains
   part of the consensus target used to fit the clean carrier.

The highest-value unsolved problem is still missing internal framework
coverage without sacrificing the clean ReconViaGen surface.

## Final status at snapshot

The goal is not complete.

What is proven:

- a clean ReconViaGen-first, scale-1, exact-500K printable exists;
- MapAnything remains active inside the production consensus target;
- silhouette and depth donor selection can add tiny verified structures while
  keeping a watertight one-component mesh;
- all promoted production stages are COLMAP-free and Pi3X-free;
- the current pipeline is plausibly under 15 minutes.

What remains:

- reduce symmetric error from about 1.067% toward the 0.2042% control;
- improve reverse p95 coverage from about 3.78% toward 0.5751%;
- recover more of the internal multi-strut framework;
- preserve ReconViaGen's smooth clay surface;
- resolve the current patch-55 exact-500K experiment;
- package the selected route into one reproducible start-to-finish command.

Resume from the 500,052-face pre-448K patch-55 artifact, not from seed
generation and not from the rough-carrier ablation ladder.
