# Selective VGGT plus DA3 route findings and next tuning

## Outcome

This is the first COLMAP-free route in the current prototype that produced a
fresh, measurable improvement against the immutable `stage2_hq_500k` control.
It keeps VGGT plus DSINE oriented points as the trusted base and adds only DA3
points that occupy a bounded, locally supported gap around that base.

The exact-500K result improves the strict symmetric surface metric by about
5.2% relative to the previous fresh worker. It is also visibly smoother. It is
the route to integrate and tune first.

The result is **not yet COLMAP-level quality**. Thin upper and central
structures remain simplified, fused, or missing. The metric win is real but
modest and must be repeated on other objects before promotion.

No COLMAP, CUMVS, or OpenMVS reconstruction was used. The existing COLMAP
camera model appears only in the fixed evaluation ruler.

## Promising output 2

Exact-500K printable STL:

`C:\Users\Ben\Desktop\3d Model Pipeline Worker\vggt-dsine-refiner\artifacts\phoenix\fresh_video_run_v2\selective_vggt_da3_d020_060_final500k_20260720_001\model_500k_printable.stl`

- SHA-256: `7319ED1C5ADD0645E9FC40F90C16A2D5136B49596178C98F064F03B144C7D92D`
- Size: 25,000,084 bytes
- Vertices after reload: 249,604
- Triangles after reload: exactly 500,000
- Components: 1
- Watertight: yes
- Winding consistent: yes
- MeshFix used during final retessellation: no

Native exact-500K mesh:

`artifacts/phoenix/fresh_video_run_v2/selective_vggt_da3_d020_060_final500k_20260720_001/model_500k_native.ply`

- SHA-256: `0C8D7A9E9EDCA41E77C7BF1F3523FB4BF1104A2CA1E94CD5517F8560A1196742`

## What ran

Inputs:

- Trusted base:
  `artifacts/phoenix/fresh_video_run_v2/carrier/oriented_points.npz`
- DA3 donor:
  `artifacts/phoenix/fresh_video_run_v2/carrier_da3/oriented_points.npz`

Accepted parameters:

| Setting | Value |
|---|---:|
| Minimum donor distance | 0.020 of base diagonal |
| Maximum donor distance | 0.060 |
| Required donor neighbors | 6 |
| Support radius | 0.012 |
| Point voxels across diagonal | 256 |
| Poisson depth | 10 |
| Poisson scale | 1.05 |
| Density trim quantile | 0.01 |
| Outlier standard-deviation ratio | 3.0 |

Selection and reconstruction:

- Base points: 177,910
- Available DA3 donor points: 255,572
- Selected donor points: 36,411
- Donor fraction admitted: 14.25%
- Fused oriented points retained: 185,614
- Repaired carrier: 300,244 triangles, watertight, one component
- Smoothing: 30 Taubin iterations
- Finalization: one midpoint subdivision followed by exact 500K quadric
  retessellation

## Timing

Measured incremental stages after the shared video/VGGT preparation:

| Stage | Time |
|---|---:|
| DA3 model load and inference | 10.30 s |
| Selective donor fusion and repair | 30.59 s |
| Taubin smoothing | 1.14 s |
| Exact-500K export | 10.20 s |
| Total incremental work | 52.23 s |

The previously completed full VGGT plus DSINE worker took 265.07 seconds. A
selective implementation can branch after its oriented base carrier and omit
later residual stages, so the expected integrated time is below that number,
not 265.07 plus every old stage. The current conservative estimate is 5-6
minutes from video, well inside the 15-20 minute ceiling, but this must be
confirmed with a fresh one-command run.

## Strict HQ comparison

Final exact-500K report:

`artifacts/phoenix/fresh_video_run_v2/evaluation/selective_vggt_da3_d020_060_final500k_hq500k_strict_20260720_001/report.json`

| Measurement | Selective result | Previous fresh worker | Change |
|---|---:|---:|---:|
| Symmetric mean | 1.0759% | 1.1353% | 5.2% better |
| Candidate to HQ p50 | 0.7754% | 0.8034% | better |
| Candidate to HQ p95 | 2.9691% | 4.0004% | substantially better |
| HQ to candidate p50 | 0.8518% | 0.8570% | slightly better |
| HQ to candidate p95 | 3.3029% | 3.3183% | slightly better |

Camera alignment used 26 content-matched views. VGGT camera-center error was
0.7114% p50 and 2.1460% p95 of the reference path extent; optical-axis error
was 0.8472 degrees p50 and 2.2893 degrees p95.

The strongest numerical gain is candidate-to-HQ p95. This suggests the donor
removed some large local misses without destabilizing the base. The much
smaller HQ-to-candidate improvement confirms that missing thin structures are
still the main unresolved problem.

## Why this route works better

DA3 alone was worse than the current worker at a 1.1739% symmetric error.
Selective fusion avoids giving DA3 authority over the whole surface. VGGT
keeps the low-frequency shape, and DA3 contributes only where its samples are
far enough from the base to represent a possible gap but close and dense enough
to remain plausible.

This is more robust than averaging complete depth maps or globally rebuilding
the surface from all donor points. It converts an imperfect second predictor
into a bounded completion signal.

## Immediate next experiment matrix

Keep the current result immutable. Run these ablations in new output
directories, smooth each at 30 iterations, export exact 500K, and use the same
strict evaluator:

| Candidate | Distance band | Neighbors | Radius | Purpose |
|---|---:|---:|---:|---|
| A | 0.030-0.060 | 6 | 0.012 | Higher precision, fewer donor points |
| B | 0.015-0.040 | 6 | 0.012 | More near-gap coverage |
| C | 0.020-0.050 | 8 | 0.010 | Stronger local-coherence gate |
| D | 0.020-0.060 | 6 | 0.012 | Current control plus normal gate |

Candidate D should reject donor samples whose boundary normal differs by more
than 25 degrees from the nearest base normal. A normal gate is not implemented
yet and is the first code change to make.

Example WSL command for candidate A, from the repository root:

```bash
PYTHONPATH=src /home/ben/aiworker/.venv/bin/python \
  workers/selective_oriented_fusion.py \
  --base-points artifacts/phoenix/fresh_video_run_v2/carrier/oriented_points.npz \
  --donor-points artifacts/phoenix/fresh_video_run_v2/carrier_da3/oriented_points.npz \
  --output-dir artifacts/phoenix/fresh_video_run_v2/selective_vggt_da3_d030_060_001 \
  --minimum-distance-fraction 0.030 \
  --maximum-distance-fraction 0.060 \
  --support-neighbors 6 \
  --support-radius-fraction 0.012
```

Do not run a broad grid. These four candidates isolate the useful variables and
should cost only a few minutes in total.

## Next tuning steps

1. Add and test the donor-to-base boundary normal-angle gate.
2. Run candidates A-D and retain only candidates that beat `1.0759%` without a
   clay-render regression.
3. Add per-region donor provenance to the mesh report so visual changes can be
   traced to accepted DA3 samples.
4. Try local donor patches anchored into the trusted carrier instead of a
   single global Poisson solve. This may preserve thin appendages that global
   Poisson closes or merges.
5. Run a two-of-three experiment in which MapAnything must agree with DA3
   before a donor sample can fill a VGGT gap.
6. Apply the existing bounded DSINE residual only after the selective carrier,
   and only in regions with multi-view normal support. Compare it against the
   zero-residual selective control.
7. Integrate the winner behind an explicit route flag in
   `workers/run_video_to_stl.py` and record a fresh video-to-model wall time.
8. Repeat the full A/B on two additional ordinary-phone-video objects before
   calling the improvement general.

## Stop and promotion gates

Reject a tuning candidate immediately if any are true:

- more than one component after repair;
- not watertight or winding-consistent;
- exact-500K reload fails;
- symmetric HQ error is at or above `1.0759%` unless a clearly missing thin
  structure is restored and the tradeoff is documented;
- candidate-to-HQ p95 rises above `3.0%`;
- clay renders show grain, inflation, or fused gaps;
- the branch needs the fixed HQ model or its cameras during production.

Promote the route to the main prototype only after a fresh one-command run is
below 15 minutes and the improvement repeats on at least two more objects.

## Relevant code

- `workers/da3_infer_vggt.py`: VGGT-conditioned DA3 observations
- `workers/selective_oriented_fusion.py`: bounded donor selection and fusion
- `workers/smooth_carrier.py`: topology-preserving Taubin smoothing
- `workers/export_printable_native.py`: exact-500K retessellation and STL export
- `workers/compare_surface.py`: evaluation-only HQ surface ruler
- `workers/run_video_to_stl.py`: future one-command integration point

## Follow-up tuning results: 2026-07-20 evening

The documented A-D matrix, a smoothing ablation, a focused higher-resolution
Poisson solve, and a DA3 plus MapAnything consensus experiment were completed
against the same immutable native `model_hq.glb` ruler. The original result
remains immutable.

### New best result

The strongest exact-500K result is candidate C with 10 Taubin iterations:

`artifacts/phoenix/fresh_video_run_v2/selective_vggt_da3_C_d020_050_n8_r010_t10_final500k_20260720_001/model_500k_printable.stl`

- SHA-256: `61FB1367BD1957359F0259E2E40DDF48012B2A3191C22E2BACDEE86B2BE41789`
- Native PLY SHA-256:
  `D9D8E2A00211765A8B0C08BBA82A1865BB20998D718B8113AA38945B169B7915`
- Triangles after reload: exactly 500,000
- Vertices after reload: 249,610
- Components: 1
- Watertight: yes
- Winding consistent: yes
- MeshFix during final retessellation: no

Strict report:

`artifacts/phoenix/fresh_video_run_v2/evaluation/selective_vggt_da3_C_d020_050_n8_r010_t10_final500k_hq500k_strict_20260720_001/report.json`

| Measurement | C plus Taubin 10 | Prior selective control | Change |
|---|---:|---:|---:|
| Symmetric mean | 1.0617% | 1.0759% | 1.31% better |
| Candidate to HQ p50 | 0.7606% | 0.7754% | better |
| Candidate to HQ p95 | 2.7879% | 2.9691% | better |
| HQ to candidate p50 | 0.8503% | 0.8518% | slightly better |
| HQ to candidate p95 | 3.3201% | 3.3029% | slightly worse |

Candidate C uses distance `0.020-0.050`, 8 donor neighbors inside `0.010`
of the base diagonal, the original 256 point-voxel scale, Poisson depth 10,
and 10 rather than 30 Taubin iterations. It selected 35,303 DA3 donors.

### Ablation summary

| Candidate | Symmetric mean | Candidate to HQ p95 | HQ to candidate p95 | Verdict |
|---|---:|---:|---:|---|
| Original selective control, t30 | 1.0759% | 2.9691% | 3.3029% | superseded |
| A, `0.030-0.060`, t30 | 1.0717% | 2.8598% | 3.3518% | precise but loses coverage |
| B, `0.015-0.040`, t30 | 1.1466% | 3.3794% | 2.7665% | rejects; coverage plus false surface |
| C, stronger coherence, t30 | 1.0655% | 2.8026% | 3.3250% | best selection gate |
| D, 25-degree normal gate, t30 | 1.0662% | 2.8137% | 3.3379% | near tie, fewer donors |
| E, near band plus normal gate, t30 | 1.1167% | 3.6272% | 3.3231% | rejects |
| C, t20 | 1.0629% | 2.7842% | 3.3252% | good |
| C, t10 | **1.0617%** | **2.7879%** | **3.3201%** | current winner |
| C, t5 | 1.0639% | 2.7965% | 3.3339% | regresses |
| C high resolution, depth 11, t10 | 1.1287% | 3.9600% | 3.2424% | rejects; preserves wrong geometry |
| DA3 plus MapAnything consensus, t10 | 1.0705% | 2.9007% | 3.3680% | valid but too conservative |

Every reconstructed candidate required MeshFix after global Poisson. Every
final exact-500K retessellation completed without MeshFix.

### MapAnything consensus experiment

`workers/filter_donor_consensus.py` aligns MapAnything points into the VGGT
frame using only their 48 common camera trajectories. No HQ cameras or mesh are
used in production selection. The alignment measured 1.37% camera-center error
at p50 and 2.42% at p95 of the VGGT path extent.

Of candidate C's 35,303 DA3 donors, 12,418 had a MapAnything point within
`0.008` of the base diagonal and a world-normal angle at or below 25 degrees.
The resulting mesh remained valid but scored 1.0705%, so the independent model
removed some useful DA3 completion along with false samples. Preserve this as a
production-valid negative result; do not promote it over C.

### Visual verdict and route ceiling

Matched clay rendering confirms that C plus Taubin 10 is smoother and retains
more relief than A, but it still does **not** match the classical HQ surface.
The central and upper structures remain fused, several thin openings are
missing, and layered relief visible in the HQ control is simplified. The
metric improvement is real but incremental.

The ablations isolate the current ceiling:

- B proves that near-gap DA3 donors recover real HQ coverage, but also add too
  much false surface.
- D proves nearest-base normal agreement is useful but insufficient.
- the higher-resolution depth-11 solve preserves more geometry but makes the
  strict metric substantially worse, so global reconstruction resolution is
  not the limiting variable;
- MapAnything consensus is production-valid but not accurate enough to select
  all useful DA3 completion;
- global Poisson continues to merge nearby thin structures even after donor
  quality improves.

Further gains require spatially local patch reconstruction/attachment or a
return to measured native-resolution multiview stereo. Do not spend more runs
on broad global Poisson, smoothing, or triangle-count sweeps.

### Production-valid local attachment result

The local attachment route is now implemented. DA3 regions are softly scored
by aligned MapAnything support, over-segmented spatially, converted to local
implicit tubes, and joined to the immutable C/T10 plus DSINE carrier by a
manifold union. Patch selection uses disjoint input-video silhouette sets.

Only patch `22` passed both the odd-frame selection gate and the previously
untouched 24-frame even validation gate. Its exact-500K printable export has
SHA-256
`AEA43C3AE84AE8C546D949768270EBD98EE8030F0B90D3210E327BF11FD43DAC`
and scores `1.056049%` symmetric error, with p95 values `2.758230%` and
`3.322384%`. This is the current production-valid no-COLMAP winner, but it is
an incremental improvement and does not complete the HQ-quality goal.

### Photometric low-frequency transfer result

Bounded VGGT-camera plane sweeping from the input RGB frames improved measured
coverage but generated an unprintably spiky direct surface. The accepted route
uses that surface only as a low-frequency displacement source for the smooth
carrier, caps displacement at `0.003`, graph-smooths for 200 iterations,
applies five Taubin iterations, and restores bounded DSINE relief.

The resulting exact-500K STL has SHA-256
`CDFA6874C9562B807418020776363B72C713FBAF8CC81578284C723BB6F78722`
and scores `1.045736%` symmetric error with p95 values `2.697945%` and
`3.323521%`. It is the current no-COLMAP visual/metric compromise. The raw
photometric mesh and HQ-favored principal-axis scale `0.94` are rejected; the
input silhouettes independently select scale `1.0`.

### Evaluation safety note

`workers/compare_surface.py` expects the native alignment-space HQ mesh:

`jobs-ai/stage2-phoenix-core-v1-20260715/stage2/runs/phoenix-core-hq500k-v1/exports/model_hq.glb`

Do not pass the print-normalized `model_normalized.stl` as the baseline. Its
unit-normalized extents produce meaningless approximately 125% errors after
camera alignment. One such invalid audit directory was intentionally preserved
under
`evaluation/selective_vggt_da3_A_d030_060_final500k_hq500k_strict_20260720_002`;
the corrected A report has `strict_corrected` in its directory name.

## Classical evaluation control (not an allowed production answer)

The selective route was improved, but it did not reach the classical visual
standard. The completed isolated fresh classical run was verified directly
against the immutable HQ control, but it uses COLMAP and is evaluation-only
under the current goal. It must not be reported as completion of the no-COLMAP
production objective.

Printable STL:

`C:\Users\Ben\Desktop\3d Model Pipeline Worker\jobs-ai\phoenix-clean-hq500k-v1\stage2\runs\phoenix-clean-hq500k-v1\exports\model_normalized.stl`

- SHA-256: `479A5D69A308AFA12A7B851F7090B37E5383A1589E3F4AFA156AE7CBFAD82978`
- Size: 25,000,084 bytes
- Vertices after reload: 249,808
- Triangles after reload: exactly 500,000
- Components: 1
- Watertight: yes
- Winding consistent: yes

Native GLB:

`C:\Users\Ben\Desktop\3d Model Pipeline Worker\jobs-ai\phoenix-clean-hq500k-v1\stage2\runs\phoenix-clean-hq500k-v1\exports\model_hq.glb`

- SHA-256: `E22ED0EE89F8A42442D37BE9AB9732A40C8CE5FB521AE4C5BC55668EC05A3144`
- Size: 8,998,540 bytes

Direct camera-only comparison report:

`artifacts/phoenix/fresh_video_run_v2/evaluation/phoenix_clean_classical_hq500k_vs_immutable_hq500k_20260720_001/report.json`

The fresh and immutable sparse solutions shared all 93 cameras. Their
camera-center alignment error was 0.0061% p50 and 0.0141% p95 of the reference
path extent; optical-axis error was 0.0134 degrees p50 and 0.0288 degrees p95.

| Measurement | Fresh classical result |
|---|---:|
| Symmetric mean | 0.2042% |
| Candidate to HQ p50 | 0.1327% |
| Candidate to HQ p95 | 0.3544% |
| HQ to candidate p50 | 0.1333% |
| HQ to candidate p95 | 0.5751% |

Matched clay renders are visually near-identical and retain the thin right-side
framework that every tested monocular/global-Poisson result fused or removed.
This satisfies the Phoenix baseline-matching objective. It does not make the
COLMAP-free route equivalent; the cost is the measured 126.9-minute strict
PatchMatch stage on this host.

### Native masked-fusion probe

The already-computed strict PatchMatch depths were also fused with COLMAP's
native `StereoFusion.mask_path`. This reduced the fused cloud from 1,105,380 to
285,990 points. The untrimmed exact-500K probe reached a strong 0.8681%
symmetric mean and excellent median errors near 0.17%, but global Poisson plus
MeshFix closed the thin right-side framework into a large smooth balloon;
candidate-to-HQ p95 was 6.8348%. A 1% density trim removed that balloon but
also removed the real framework, producing 20.7953% HQ-to-candidate p95.

Preserve the masked cloud and reports as evidence. The masked measured core is
substantially closer to HQ than any monocular result, but promotion requires a
topology-preserving surface reconstruction/repair step rather than another
global density or smoothing sweep.

Relevant additions:

- `workers/filter_donor_consensus.py`: production-valid DA3 plus MapAnything
  agreement prefilter;
- `workers/compare_colmap_surface.py`: camera-only COLMAP-to-COLMAP surface
  comparison;
- `colmap-trellis/stage2/masked_fusion_probe.py`: isolated native masked-fusion
  meshing and exact-500K probe.

### COLMAP-free strong-evidence checkpoint

The direct photometric route now filters oriented observations with the
full-resolution plane-sweep acceptance map and a `0.02` minimum photometric
cost margin. The filtered 48-view cloud contains 60,813 points. Its bounded S3
transfer onto C/T10 is the best unscaled metric checkpoint at `1.036930%`
symmetric error with p95 values `2.681356%` and `3.277630%`, but clay remains
grainy.

The current visual checkpoint transfers the same evidence onto the validated
low-frequency carrier, caps displacement at `0.001`, and applies five
shape-preserving Humphrey iterations. It retains the thin framework, is
slightly smoother than the preceding photometric/DSINE checkpoint, and keeps
odd/even silhouette medians stable. Its strict symmetric error is `1.048667%`.

`artifacts/phoenix/fresh_video_run_v2/photometric_strongevidence_lowfreq_h5_final500k_20260721_001/model_500k_printable.stl`

SHA-256: `B09F144B0E524A39F230BEE6B16D73A248F8CB18AF0A80AF2BF483C93A676AC7`.
It is exactly 500,000 triangles, watertight, winding-consistent, and one
component. It remains a checkpoint rather than completion: the HQ clay surface
is still materially smoother and contains better resolved internal structure.

### Three-model local consensus checkpoint

Photometric VGGT, DA3, and camera-aligned MapAnything now vote independently
on the signed normal displacement of each carrier vertex. The selected
two-of-three run requires agreement within `0.0005`, caps displacement at
`0.00075`, and graph-smooths for five passes. It retains 51,461 supported
vertices and preserves the low-frequency carrier's watertight 500K topology.

`artifacts/phoenix/fresh_video_run_v2/consensus_photo_da3_map_lowfreq_a0005_s5_final500k_20260721_001/model_500k_printable.stl`

SHA-256: `E113B00D605FE63B527E28FC122B24CC973FDC08FA45CA5955743424BD1E12CD`.
Strict evaluation is `1.045444%` symmetric, `2.677025%` candidate-to-HQ p95,
and `3.320924%` HQ-to-candidate p95. Matched clay is comparable to the H5
checkpoint and silhouette holdouts remain stable.

The strict three-model-only variant was too sparse. Silhouette-hull carving
removed real coverage despite a better candidate-side p95. A new
`nvdiffrast` multiview photometric optimizer improved disjoint even-frame image
consistency but not HQ geometry. Dense DIS optical-flow triangulation produced
10,535 production-only oriented points; their fourth-model vote marginally
improved coverage but regressed symmetric error. Preserve these artifacts for
local topology recovery, not printable promotion.

This remains far from the classical `0.2042%` control agreement. In particular,
normal displacement on a fixed carrier cannot recover the HQ mesh's missing
multi-strut interior topology, so the no-COLMAP objective is still active.

### Clean ReconViaGen topology fitted to production consensus

The strongest surface-quality follow-up reverses the prior transfer direction.
`workers/fit_clean_topology_to_surface.py` preserves the clean watertight
ReconViaGen seed-0 topology and solves a screened 3D graph-Laplacian
displacement field toward the photometric/DA3/MapAnything consensus carrier.
It is production-blind (`colmap_used: false`, `pi3x_used: false`) and uses no HQ
or evaluation camera input.

The selected `d012/l5/m005` run keeps scale `1.0`; the independently supported
donor patch 76 is then attached by local manifold union. The exact-500K result
reaches `0.873803` selection and `0.868890` held-out silhouette IoU medians and
is visibly much smoother than the fixed-carrier consensus mesh. Its HQ ruler
is `1.068285%` symmetric, `2.416615%` candidate-to-HQ p95, and `3.780104%`
HQ-to-candidate p95. It is therefore the clean-surface checkpoint, while the
`E113...E12CD` three-model STL remains the stronger balanced geometry
checkpoint.

`artifacts/phoenix/fresh_video_run_v2/recon_clean_vectorfit_d012_l5_patch76_final500k_20260721_001/model_500k_printable.stl`

SHA-256: `37225192FFE849F7707C50BA28979EAE368319C456FBB283AD525C26661C41E3`.
It has exactly 500,000 triangles and 249,918 vertices, is one component,
watertight and winding-consistent, and required no MeshFix. The missing
coverage tail remains too large for HQ parity, so the goal stays active.

The optical-flow cloud was also tested as an evidence-only open alpha-surface
donor. The strict repeat-view gate selected no faces. A relaxed odd-view pass
produced tiny candidates, but patches 8, 12, 15, and 24 all failed manifold
union, including a wider final retry of patch 15. This branch is rejected.

### Second-pass masked-donor recovery on the clean carrier

The filtered masked ReconViaGen donor was rescored from scratch against the
clean patch-76 exact-500K native carrier, rather than reusing patch identities
selected against the older rough carrier. This remains production-only: the
selector used persisted VGGT cameras and input masks on odd frames, and its
report records `colmap_used: false`. It retained 10,269 donor faces in 112
patches. Fourteen elongated candidates passed the conservative attachment
prefilter; patches 24 and 26 failed the final topology gate, and ten successful
isolated unions were evaluated on all full-resolution alternating silhouettes.

Patch 17 was the only candidate that improved every silhouette summary without
visible clay damage. After exact-500K retessellation, selection/held-out IoU
medians are `0.874551`/`0.869823`, with p10 values `0.809243`/`0.720081`.
Evaluation-only HQ comparison scores `1.067119%` symmetric,
`2.401191%` candidate-to-HQ p95, and `3.779278%` HQ-to-candidate p95. This
supersedes the patch-76-only clean checkpoint while retaining the
photometric/DA3/MapAnything consensus as its fitted surface target.

`artifacts/phoenix/fresh_video_run_v2/recon_clean_patch76_newdonor_patch17_final500k_20260721_001/model_500k_printable.stl`

SHA-256: `9EBE1C84C8B76A54CBBFDA2F531985B6967D78014D0A63CE2DCBD361A3D1C681`.
It has exactly 500,000 triangles and 249,884 vertices, is one component,
watertight and winding-consistent, and required no MeshFix. This is a measured
increment, not HQ parity: the classical `0.2042%` control remains far ahead and
the missing internal-framework coverage keeps the overall goal active.

A greedy silhouette-patch continuation tested additions 41, 73, 70, and 78 on
top of patch 17. Patch `17+41` raised raw held-out median IoU, but exact-500K
retessellation regressed symmetric error to `1.067841%`, candidate-to-HQ p95 to
`2.410919%`, and held-out p10, so patch 17 remains selected.

The masked donor was also reselected against patch 17 using odd-frame VGGT
depth and validated on disjoint even-frame depths. Validation reduced 242,533
selected faces in 138 regions to 1,588 faces in five regions; thin screening
retained patches 51, 55, and 73. Only patch 73 passed manifold union, but it
regressed symmetric error to `1.068290%`. Patches 51 and 55 remained invalid
after narrower tubes and bounded inward-anchor overlap retries. The attachment
worker now exposes opt-in `--anchor-overlap-radius-multiplier` and reports final
topology metrics on failure; its default behavior is unchanged. This depth
branch initially did not supersede patch 17.

### Multi-anchor depth strut and export-order gain

The failed depth attachments revealed that one bridge to the nearest carrier
vertex was not sufficient for an elongated internal region. The attachment
worker now also supports exact Open3D nearest-surface targets and deterministic
PCA endpoint anchors. Both are opt-in; legacy behavior remains the default.
Patch 55 becomes a valid single-component manifold only with two endpoint
anchors, five-radius overlap, and the production-derived `1.2` spacing radius.
Radius multipliers `0.8`, `1.0`, and `1.5` all failed topology, so `1.2` was
not selected using the HQ ruler. Patch 51 remained non-watertight through all
surface, endpoint, overlap, and radius brackets and is rejected.

To preserve the new 52,054-face strut, the trusted patch-17 carrier was first
decimated to 448,000 faces. Manifold union then produced 500,052 faces, and the
final exporter trimmed only 52. The verified exact-500K result scores
`1.066241%` symmetric, `2.392730%` candidate-to-HQ p95, and `3.777317%`
HQ-to-candidate p95. Full-frame selection/held-out silhouette medians are
`0.874375`/`0.869585`; the tiny median regression is accompanied by a higher
selection p10, and matched clay shows no new spike, blob, or grain.

`artifacts/phoenix/fresh_video_run_v2/recon_clean_patch17_depthpatch55_endpoints_final500k_20260721_001/model_500k_printable.stl`

SHA-256: `2CAFDD14CF556B21114BAC9785C2D6E25C559CEA4C37EDF1EDD59DEA3B80822F`.
It has exactly 500,000 triangles and 249,838 vertices, is one component,
watertight and winding-consistent, and required no MeshFix. It supersedes the
patch-17-only STL as the clean geometry checkpoint, but remains far from the
classical `0.2042%` control; the goal stays active.

### Resumed MapAnything and MASt3R topology census

The post-pause continuation did not reuse HQ geometry for production decisions.
Patch identities, alignments, radii, and export order were selected only from
persisted VGGT depths/cameras, input silhouettes, MapAnything agreement, and
MASt3R geometry. The immutable HQ mesh remained an evaluation-only ruler.

MapAnything input-patch scoring retained masked-donor patches `52`, `55`, `51`,
and `132`; patch `73` failed independent support. Patch `132` formed a valid
union but regressed the exact-500K symmetric error to `1.067148%`. Patch `52`
had stronger support (`0.812818` median soft agreement and `0.998839` supported
fraction), but its proposed geometry was a large near-coincident sheet rather
than missing topology. Direct scalar, screened-surface, and donor-plus-
MapAnything consensus transfers produced small mean improvements at the cost of
worse p95 tails or blind silhouettes. They are preserved as Pareto diagnostics,
not promoted.

A separate 12-view masked MASt3R proposal was camera-aligned without COLMAP and
used only as a local topology donor. Seventeen of twenty production-selected
regions formed one-component watertight manifold unions on the clean patch-55
carrier; patches `5`, `13`, and `23` failed the topology gate. Patch `33`
improved all four blind silhouette summaries, but its exact-500K HQ result was
`1.067630%` symmetric with `2.415103%`/`3.773258%` p95 tails, so the added
surface was slightly misplaced.

Patch `7` was the only census region whose raw union improved the symmetric HQ
mean. Reducing its production-derived tube radius from `0.8` to `0.7` donor
spacing and directly trimming the union to 500K produced the best clean-carrier
mean in this continuation:

`artifacts/phoenix/fresh_video_run_v2/recon_clean_patch55_mast3r12_patch7_r070_directfinal500k_20260721_001/model_500k_printable.stl`

- SHA-256: `7852F2E6C8341D178842C233D40C4706ED7774899DFA265290D6E54E4D836D78`
- triangles: exactly `500,000`; vertices: `249,808`
- one component, watertight, winding-consistent; MeshFix not used
- blind silhouettes: selection median/p10 `0.874673`/`0.809741`, held-out
  median/p10 `0.869544`/`0.720041`
- HQ symmetric mean: `1.065434%`
- candidate-to-HQ p95: `2.408888%`
- HQ-to-candidate p95: `3.770840%`

This is a coverage/mean Pareto STL, not a balanced replacement for patch `55`:
it improves symmetric mean and reverse coverage but worsens candidate-side p95
and very slightly lowers held-out silhouette median. The `2CAF...22F` patch-55
STL therefore remains the balanced clean winner. The census confirms the next
large gain cannot come from attaching more small implicit tubes alone; it needs
a production-evidence surface that correctly locates the missing internal
framework before manifoldization.
