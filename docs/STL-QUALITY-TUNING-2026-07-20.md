# STL quality tuning checkpoint

## Verdict

The goal is not complete. The best quality-balanced COLMAP-free candidate is
now at `0.915300%` symmetric HQ-diagonal error, but it still does not reproduce
the immutable Phoenix HQ 500K control's thin upper and central topology.

Three checkpoints are worth preserving:

1. Best quality-balanced printable: candidate C/T10 plus DSINE, refined by
   direct multiview photometric evidence, spatially smoothed for five passes,
   then fitted by bounded differentiable silhouettes before the existing
   baseline-blind `0.940` longest-axis correction, at `0.915300%` symmetric
   error.
2. Best diagnostic score: the same photometric transfer with only two
   smoothing passes reaches `0.909411%`, but matched clay renders show too much
   high-frequency grain, so it is not the promoted STL.
3. Best score before shape calibration: selective VGGT plus DA3 candidate C with no
   Taubin smoothing, at `1.053126%` symmetric HQ-diagonal error.
4. Best pre-photometric visual/metric balance: candidate C with 10 Taubin iterations
   plus bounded multi-view DSINE transfer, at `1.058494%` symmetric error.

The PCA correction survives final uniform normalization because it is
anisotropic. Isotropic scale ablations were not promoted because printable
normalization cancels them.

## Current printable checkpoint

`artifacts/phoenix/fresh_video_run_v2/diff_silhouette_photometric_s5_i160_d002_pca094_final500k_20260721_001/model_500k_printable.stl`

- SHA-256: `B74848033C85109A5641CBE6739C4BD0A77206CEE896372D3ED3B7F7DA63F86B`
- triangles: exactly 500,000
- vertices after reload: 249,610
- components: 1
- watertight: yes
- winding consistent: yes
- MeshFix during finalization: no

Native mesh SHA-256:
`50F65FFF8EFAAF4E14A820F02DAA036075E83BC280D6B60A90B15C4B23C7847B`

Strict report:
`artifacts/phoenix/fresh_video_run_v2/evaluation/diff_silhouette_photometric_s5_i160_d002_pca094_hq_strict_20260721_001/report.json`

## Measured ranking

| Candidate | Symmetric | Candidate to HQ p95 | HQ to candidate p95 | Visual verdict |
|---|---:|---:|---:|---|
| C/T10 plus DSINE, photometric transfer S2, PCA 0.940 | 0.909411% | 1.9207% | 3.1166% | metric diagnostic only; visibly too grainy |
| Photometric S5 plus regularized silhouette fit, PCA 0.940 | 0.915300% | 1.9253% | 3.1372% | promoted; held-out silhouettes improve without visible roughness |
| C/T10 plus DSINE, photometric transfer S5, PCA 0.940 | 0.915849% | 1.9161% | 3.1371% | superseded balance; cleaner than S2/S3 |
| C, T10 plus DSINE, PCA 0.940 | 0.922879% | 1.9243% | 3.1391% | superseded printable; topology gap remains |
| C, T10 plus DSINE, hull carve, PCA 0.940 | 0.926009% | 1.8618% | 3.2806% | better precision, worse missing coverage; rejected |
| C, no smoothing | 1.053126% | 2.7385% | 3.3083% | best metric, too grainy |
| C, T10 plus DSINE | 1.058494% | 2.7796% | 3.3240% | current balanced checkpoint |
| MapAnything consensus C, no smoothing | 1.059942% | 2.7845% | 3.3445% | independent veto removes useful coverage |
| C, T30 plus DSINE | 1.061289% | 2.7987% | 3.3301% | calmer but less relief |
| C, T10 | 1.061722% | 2.7879% | 3.3201% | useful intermediate |
| C, T30 | 1.065509% | 2.8026% | 3.3250% | first matrix winner |
| Previous selective control | 1.075869% | 2.9691% | 3.3029% | superseded |
| Previous fresh VGGT worker | 1.135320% | 4.0004% | 3.3183% | original comparison control |

Candidate C uses a `0.020-0.050` base-diagonal gap band, 8 donor neighbors,
and a `0.010` support radius. It retains 35,303 DA3 donor points.

The current checkpoint improves symmetric error by 18.71% relative to the
previous fresh VGGT worker and by 14.22% relative to the previous selective
control. It is still not a visual match for HQ 500K.

## New implementation work

- `workers/selective_oriented_fusion.py` now supports a donor/base normal-angle
  gate, trajectory-aligned third-model consensus, and Poisson linear-fit
  ablation.
- `workers/transfer_to_carrier.py` now supports native-coordinate residual
  transfer so the existing bounded DSINE fit can be mapped onto a selective
  carrier without changing topology.
- `workers/scale_native_mesh.py` supports a topology-preserving correction
  along the longest principal axis.
- `workers/tsdf_depth_fusion.py` provides visibility-aware depth fusion.
- `workers/ball_pivot_oriented_fusion.py` tests a local mesher that does not
  globally fill gaps.
- `workers/intersect_carrier_with_hull.py` performs robust manifold boolean
  intersection between a trusted carrier and a silhouette hull.
- `workers/compare_surface.py` now reads indexed mesh NPZ artifacts directly.
- Focused tests cover the normal gate, two-donor consensus gate, scale
  calibration, ball-pivot spacing, TSDF observation filtering, and boolean
  volume preparation.

MapAnything trajectory alignment used all 48 common cameras. The recovered
MapAnything-to-VGGT similarity scale was `0.3261006296`; the strict two-of-three
gate retained 12,418 of candidate C's 35,303 donors.

The bounded DSINE transfer on C/T10 affected 43.92% of vertices. Absolute
native displacement was `0.0000963` at p50, `0.0006637` at p95, and capped
below `0.002`.

## Rejected experiments

- Candidate B admitted 54,387 donor points and regressed to `1.146566%`.
- A 25-degree base-normal gate was safe but did not beat candidate C.
- MapAnything consensus was valid and independently aligned, but did not beat
  C because it rejected useful DA3 coverage.
- A 512-across, Poisson-depth-11 solve inflated an outlier region and raised
  candidate-to-HQ p95 to `4.2055%`.
- Poisson linear-fit regressed from `1.053126%` to `1.056341%`.
- Global smoothing monotonically calmed grain while erasing useful relief.
- A 384-across masked DA3 TSDF contracted the object and regressed to
  `2.235949%` symmetric error, with `6.8937%` HQ-to-candidate p95.
- A 36-of-48, 256-across silhouette hull recovered coverage but was inflated
  and faceted at `2.051594%` symmetric error. The stricter 46-of-48 hull was
  incomplete, with `24.9055%` HQ-to-candidate p95.
- Ball pivoting preserved openings without Poisson's global bridging, but the
  largest raw component was open/faceted and regressed to `1.323019%`.
- Intersecting the carrier with the robust hull removed `1.1%` of volume and
  improved candidate-to-HQ p95 after PCA, but removed useful coverage and
  regressed the symmetric metric to `0.926009%`.

## Next experiment

Do not run another broad global-Poisson grid. The clay comparison proves that
the remaining gap is structural: thin branches are merged or absent even when
the mean surface score improves.

The next route should keep candidate C/T10 plus DSINE as the immutable carrier
and reconstruct only connected donor patches in unsupported regions. Retain
per-patch DA3 and MapAnything provenance, attach patches only where their
boundary agrees with the carrier, and reject a patch before global repair if
it does not improve held-out thin-structure coverage. Global Poisson should no
longer be allowed to close the entire object after donor selection.

## Baseline-blind scale and soft-patch follow-up

`workers/calibrate_scale_from_silhouettes.py` tested whether the HQ-favored
approximately `0.968` contraction could be selected from production-valid
evidence. It could not. Alternating VGGT-camera silhouettes selected `1.005`;
the untouched alternating views also peaked around `1.005`. The smaller HQ
surface error at `0.968` therefore remains evaluation-only knowledge and must
not become a production calibration.

`workers/score_donor_patches.py` replaces the destructive MapAnything
point-by-point veto with soft region scores. A deterministic grid
over-segmentation at `0.030` of the carrier diagonal produced 721 local
regions. 230 passed MapAnything position/normal support plus carrier-boundary
attachment gates, retaining 26,063 of candidate C's 35,303 donors (73.83%).
The former strict consensus retained only 12,418 (35.18%).

The controlled global-Poisson ablation of those regions is exact 500K,
watertight, winding-consistent, one component, and used no COLMAP in the
reconstruction path. After T10 and the same bounded DSINE transfer it scored:

- symmetric mean: `1.059035%`
- candidate-to-HQ p95: `2.728899%`
- HQ-to-candidate p95: `3.344939%`

This is not a winner over C/T10 plus DSINE (`1.058494%`) and matched clay views
are nearly indistinguishable. The selector is useful infrastructure, but the
experiment confirms that filtering followed by another global Poisson solve
cannot restore the missing framework. Continue with local patch meshing and
attachment; do not promote this ablation.

## Local topology attachment follow-up

`workers/attach_supported_tubes.py` implements the first topology-changing
local route. It converts only thin, high-confidence DA3/MapAnything regions
into small watertight implicit tubes, connects each to its nearest carrier
collar, and performs a manifold union. The full carrier is never voxelized or
reconstructed.

Patch candidates were evaluated at scale `1.0` using video silhouettes only.
Odd frames supplied patch selection evidence. The 24 even frames remained
untouched until final validation. `workers/select_patch_attachments.py`
codifies the disjoint-view rule and selected only patch `22`; HQ geometry and
cameras were not used by the selector.

The exact-500K generalized result is:

`artifacts/phoenix/fresh_video_run_v2/local_tube_patch22_generalized_final500k_20260720_001/model_500k_printable.stl`

- SHA-256: `AEA43C3AE84AE8C546D949768270EBD98EE8030F0B90D3210E327BF11FD43DAC`
- native SHA-256: `1FDED2A2E75F8C23FA8040AFE5DFF079F50497B824CF021D7EFB0AF33436F149`
- triangles: exactly `500,000`
- vertices: `249,610`
- components: `1`
- watertight: `true`
- winding-consistent: `true`
- MeshFix during final export: `false`
- symmetric HQ evaluation error: `1.056049%`
- candidate-to-HQ p95: `2.758230%`
- HQ-to-candidate p95: `3.322384%`

This narrowly improves C/T10 plus DSINE (`1.058494%`) using a reproducible,
production-valid selection path. Matched clay renders show no visible union
artifact. It was the no-COLMAP winner at that checkpoint, but the overall goal remains
incomplete because the surface and thin-framework gap to the classical HQ
control (`0.2042%` fresh-classical agreement) is still large.

## Direct photometric refinement follow-up

The reconstruction path is now explicitly and completely COLMAP-free.
`workers/photometric_depth_refine.py` performs a small GPU plane sweep around
the persisted VGGT depth, using the original RGB frames, persisted VGGT
cameras, foreground masks, ring neighbours at offsets one and two, local RGB
normalization, cross-view depth consistency, and a minimum of two supporting
views. It does not estimate or import a COLMAP camera or depth map.

The 48-frame run at 259 across tested nine scales from `0.96` through `1.04`.
It accepted 94,615 work-grid pixels, averaging 77.61% of each frame's valid
work region, in 15.45 seconds. Depth-derived oriented fusion retained 264,544
points. Its standalone carrier had the best observed missing-coverage term
(`2.4656%` HQ-to-candidate p95), but was too rough and regressed to `1.007345%`
uncalibrated symmetric error. It was therefore used only as bounded evidence,
not as the output topology.

`workers/transfer_evidence_to_carrier.py` transfers robust median
point-to-plane residuals onto the trusted exact-500K C/T10 plus DSINE carrier.
It requires local normal agreement, a bounded match distance, enough neighbour
support, a low residual MAD, and a hard `0.002` native displacement cap. The
promoted five-pass setting accepted 163,362 of 249,610 carrier vertices
(65.45%); its absolute displacement was `0.000273` at p50 and `0.001060` at
p95. Topology never changes during transfer.

After the already-established `0.940` baseline-blind principal-axis correction,
the promoted printable scores:

- symmetric mean: `0.915849%`
- candidate-to-HQ p95: `1.916148%`
- HQ-to-candidate p95: `3.137136%`
- triangles: exactly `500,000`
- vertices: `249,610`
- components: `1`
- watertight and winding-consistent: `true`
- MeshFix during final export: `false`
- reconstruction manifests: `colmap_used: false`

For diagnostic purposes, two smoothing passes reached `0.909411%`, the lowest
surface-distance score so far, while three passes reached `0.912426%` at its
best narrow calibration. Both were rejected as printables because matched clay
views exposed more granular high-frequency relief than the five-pass result.
The alpha-shape, standalone photometric carrier, and local-tube-plus-PCA routes
were also rejected: they either remained open/faceted, overfit scattered donor
proximity, or failed to improve the promoted visual/metric balance.

This is a real incremental improvement, not parity. The unchanged carrier
topology still lacks the HQ control's thin upper and central framework. The
next material gain must recover those branches from production evidence rather
than adding more whole-surface grain or invoking another global Poisson solve.

## Differentiable silhouette follow-up

`workers/fit_carrier_to_silhouettes.py` adds a model-free refinement stage. It
uses `nvdiffrast` to optimize only bounded displacements along the fixed carrier
vertex normals against the original foreground masks and persisted VGGT
cameras. The mesh connectivity never changes. Odd frames drive optimization;
all 24 even frames remain untouched until validation. The worker has no COLMAP
input and records `colmap_used: false`.

The promoted regularized run used 160 iterations, four views per batch, a
`0.002` hard displacement bound, graph-edge smoothness, and magnitude
regularization. Actual changes were much smaller: absolute displacement p50
was `0.00000720`, p95 was `0.00005507`, and max was `0.00042462`. Median Dice
improved from `0.933906` to `0.934867` on the odd training views and from
`0.928726` to `0.929049` on the untouched even views. Matched clay views are
effectively unchanged, while strict symmetric error improves from `0.915849%`
to `0.915300%`.

A harder-view-weighted variant improved held-out Dice further to `0.930054`,
but permitted isolated displacement up to `0.002013`, showed slightly rougher
clay relief, and regressed strict symmetric error to `0.915382%`. It is retained
as a diagnostic and is not promoted. Pi3X was explicitly excluded by user
direction and was never executed; no Pi3X artifact entered this route.

## Direct photometric depth follow-up

`workers/photometric_depth_refine.py` performs a bounded CUDA plane sweep
around persisted VGGT depth using neighboring RGB frames, VGGT cameras, and
foreground masks. It is COLMAP-free. The 259-pixel, neighbor-offset `1/2`
run accepted roughly 72-76% of valid pixels in the first frames and produced a
surface with much better HQ coverage, but its direct Poisson carrier was
visually unusable: severe spikes and micro-roughness increased native area to
`0.5187`. Its exact-500K `1.008892%` score is therefore not a printable winner.

The apparent `0.941762%` principal-axis-scaled photometric result is also
rejected. A baseline-blind principal-axis silhouette sweep selected `1.0`, not
the HQ-favored `0.94`; the contraction cannot enter production.

`workers/transfer_surface_to_carrier.py` instead transfers only the normal
component of the measured photometric surface to the smooth C/T10 plus DSINE
carrier, then graph-low-passes that scalar field. The current visual/metric
compromise uses:

- maximum displacement: `0.003`
- graph smoothing: `200` iterations at weight `0.5`
- topology-preserving Taubin smoothing: `5` iterations
- bounded DSINE residual reapplied after smoothing

Printable STL:

`artifacts/phoenix/fresh_video_run_v2/photometric_lowfreq_s200_cap003_t5_dsine_final500k_20260721_001/model_500k_printable.stl`

- SHA-256: `CDFA6874C9562B807418020776363B72C713FBAF8CC81578284C723BB6F78722`
- native SHA-256: `739CF43CC8D3720A730B556E8A888EF9B6EA024FE821E866C71388AEEB9B4E94`
- triangles: exactly `500,000`
- vertices: `249,610`
- one component, watertight, winding-consistent
- MeshFix during final export: `false`
- symmetric HQ evaluation error: `1.045736%`
- candidate-to-HQ p95: `2.697945%`
- HQ-to-candidate p95: `3.323521%`

Matched clay is substantially cleaner than the direct photometric carrier and
comparable to the previous C/T10 plus DSINE carrier, though it remains visibly
rougher than the classical HQ surface. On both odd and even video halves it
improves 13 of 24 silhouette views and has positive median IoU delta, while a
few outlier views make mean delta slightly negative. Treat it as the current
visual/metric compromise, not completion of the HQ-quality objective.

## Strong photometric evidence gate and shape-preserving smoothing

Photometric observations now persist full-resolution acceptance and residual
margin maps. `build-oriented-carrier` can require accepted pixels and a
minimum cost margin, preventing unchanged or weak plane-sweep pixels from
entering the fused evidence cloud. The `0.02` margin run retained 60,813 fused
oriented points from 48 views; every production report records
`colmap_used: false`.

Transferring that evidence directly to C/T10 produced the best unscaled
production-valid distance result so far: `1.036930%` symmetric error,
`2.681356%` candidate-to-HQ p95, and `3.277630%` HQ-to-candidate p95. Its clay
surface remains too grainy for HQ-quality completion.

For the visual checkpoint, strong evidence was instead applied to the
low-frequency/Taubin carrier with a `0.001` displacement cap, then smoothed for
five iterations with the shrink-resistant Humphrey filter. Odd/even silhouette
medians remain effectively unchanged; the even held-out median improves from
`0.869247` to `0.871390`. The tradeoff is a slightly weaker `1.048667%`
symmetric HQ error, while matched clay is visibly smoother and retains the thin
framework.

Printable visual checkpoint:

`artifacts/phoenix/fresh_video_run_v2/photometric_strongevidence_lowfreq_h5_final500k_20260721_001/model_500k_printable.stl`

- SHA-256: `B09F144B0E524A39F230BEE6B16D73A248F8CB18AF0A80AF2BF483C93A676AC7`
- exactly `500,000` triangles and `249,610` vertices
- one component, watertight, winding-consistent
- MeshFix during export: `false`

This supersedes the prior file as the visual-quality checkpoint, but does not
meet the classical HQ surface standard. Preserve the direct strong-evidence S3
artifact separately as the numerical checkpoint.

## Cross-model consensus and direct video correspondence follow-up

`workers/transfer_consensus_evidence_to_carrier.py` estimates a robust signed
normal offset independently from photometric VGGT, DA3, and camera-aligned
MapAnything point clouds. A carrier vertex moves only when at least two models
agree within a bounded offset interval. The alignment uses all 48 production
cameras and the stage records `colmap_used: false`.

The selected visual/metric checkpoint uses a `0.0005` agreement interval,
`0.00075` displacement cap, and five graph-smoothing passes. It moves 51,461
of 249,610 vertices and lowers native area to `0.187821`. Compared with the
preceding H5 checkpoint, strict symmetric HQ error improves from `1.048667%`
to `1.045444%`; candidate-to-HQ p95 is `2.677025%` and HQ-to-candidate p95 is
`3.320924%`. Odd-frame selection and held-out silhouette medians both improve;
the even held-out median changes by only `-0.000920` while its p10 improves.

Printable checkpoint:

`artifacts/phoenix/fresh_video_run_v2/consensus_photo_da3_map_lowfreq_a0005_s5_final500k_20260721_001/model_500k_printable.stl`

- SHA-256: `E113B00D605FE63B527E28FC122B24CC973FDC08FA45CA5955743424BD1E12CD`
- exactly `500,000` triangles and `249,610` vertices
- one component, watertight, winding-consistent
- MeshFix during export: `false`

Three structural/photometric branches were retained but rejected:

- strict three-of-three consensus was too sparse at 18,648 vertices;
- silhouette-hull intersection improved candidate-to-HQ p95 to `2.475101%`
  but deleted real coverage and worsened HQ-to-candidate p95 to `3.464189%`;
- differentiable multiview mesh fitting improved genuinely disjoint even-frame
  photometric loss by about 1.56%, but did not improve HQ geometry or clay.

`workers/triangulate_optical_flow_evidence.py` also triangulates dense DIS
optical-flow tracks with VGGT cameras. The first run retained 10,535 oriented
points from 47 pairs. Adding them as a fourth consensus vote slightly improved
coverage but regressed the other HQ metrics, so the flow cloud is evidence for
future topology recovery rather than part of the promoted STL.

The remaining gap is structural. Fixed-topology displacement can refine the
existing surface but cannot create the HQ control's multiple internal struts
and openings. The objective remains incomplete.

## Clean-topology screened-vector checkpoint

The ReconViaGen branch was revisited in the opposite transfer direction.
`workers/fit_clean_topology_to_surface.py` keeps the clean, watertight seed-0
ReconViaGen topology and solves a screened three-dimensional displacement
field toward the production-only photometric/DA3/MapAnything consensus
surface. Closest-surface constraints are tapered by distance and normal
agreement; a graph Laplacian and magnitude screen prevent the spikes produced
by the earlier independently smoothed scalar offsets. The worker accepts no
camera, COLMAP, Pi3X, or HQ input and records both `colmap_used: false` and
`pi3x_used: false`.

The selected run uses a `0.012` displacement cap, Laplacian weight `5`, and
magnitude weight `0.05`. Silhouette-supported donor patch 76 is then attached
with the existing local manifold-union gate. At the independently
silhouette-valid scale `1.0`, the final exact-500K selection/held-out IoU
medians are `0.873803`/`0.868890` with p10 values `0.809017`/`0.719521`.
Matched clay is substantially smoother than every VGGT/DA3/MapAnything carrier
checkpoint and retains the perch/dish framework. Exact-500K native evaluation
scores `1.068285%` symmetric HQ error, `2.416615%` candidate-to-HQ p95, and
`3.780104%` HQ-to-candidate p95. The last tail exposes the remaining
missing-coverage/topology gap; this is a visual surface checkpoint, not HQ
parity.

Printable clean-surface checkpoint:

`artifacts/phoenix/fresh_video_run_v2/recon_clean_vectorfit_d012_l5_patch76_final500k_20260721_001/model_500k_printable.stl`

- SHA-256: `37225192FFE849F7707C50BA28979EAE368319C456FBB283AD525C26661C41E3`
- exactly `500,000` triangles and `249,918` vertices
- one component, watertight, winding-consistent
- MeshFix during export: `false`

ReconViaGen seed 1 was also generated successfully with the SM120-safe backend
split (`XFORMERS_DISABLED=1`, dense SDPA, sparse xFormers). It was rejected
before HQ scoring because its held-out silhouette IoU median was only
`0.624511`. Direct silhouette-only and photometric deformation of seed 0 also
failed held-out gates. Preserve the clean vector-fit worker and artifact, but
continue topology recovery rather than claiming completion.

An optical-flow topology probe reconstructed alpha surfaces from the 10,535
direct VGGT-camera triangulations. The strict repeat-view silhouette gate found
zero donor faces. A relaxed odd-view discovery pass found 27 tiny patches, but
the four strongest elongated candidates (8, 12, 15, and 24) all failed the
local manifold-union topology gate, including a final wide-radius retry of
patch 15. No optical-flow patch mesh was written or promoted.

## VGGT-selected ReconViaGen topology proposals

`workers/run_reconviagen_vggt_selected.py` runs the cached ReconViaGen VGGT
checkpoint with no COLMAP or Pi3X inputs. It selects views from persisted VGGT
camera centers and can inject persisted object masks as RGBA, bypassing the
checkpoint's internal BiRefNet segmentation. `workers/align_mesh_to_carrier.py`
uses robust PCA scale followed by scale-locked rigid ICP; reflections are
forbidden. `workers/screened_surface_guidance.py` solves a screened sparse
graph-Laplacian displacement field, preserving the trusted carrier topology.

Results so far:

| Proposal or transfer | Topology / visual verdict | Strict symmetric HQ error |
|---|---|---:|
| unmasked 12-view seed 0 | clean, simplified; largest component watertight | `1.137584%` |
| unmasked nearest transfer, cap `0.002` | area-inflated and grainy; rejected | `0.902622%` |
| unmasked screened transfer, L500 | stable area and clay; silhouette regression | `0.910644%` |
| masked 12-view seed 0 | better anatomy, five components, open gaps | `1.244223%` |
| masked screened transfer, L500 | stable topology but metric regression | `0.930691%` |

The unmasked screened candidate changes native area from `0.197419` to
`0.197003`, remains one component, watertight, winding-consistent, and exactly
500,000 triangles. Despite improving the strict ruler, its full-resolution
held-out silhouette IoU median changes from `0.869144` to `0.867375`, so it is
not promoted. A final differentiable silhouette correction overfit its
training split and also failed the held-out gate. Isotropic and principal-axis
silhouette scale sweeps likewise failed their untouched splits.

The filtered masked rerun excludes only outliers identified without HQ data:
frames `19`, `20`, `24`, and `48`. It selected frames `1`, `4`, `6`, `11`,
`16`, `21`, `27`, `32`, `35`, `38`, `41`, and `45`, produced 431,016
triangles, is watertight and winding-consistent, but contains 21 components.
Do not treat it as printable until alignment, largest-component isolation, and
all evaluation gates complete.

## Silhouette-supported donor topology

The filtered masked proposal was aligned, reduced to its largest watertight
component, and fitted using only persisted VGGT cameras and masks. Standalone
strict error remained `1.430775%`, so replacement was rejected. Instead,
`workers/select_silhouette_donor_patches.py` aggregates odd-frame silhouette
support and contradiction in object-space cells and exposes only repeat-view
donor regions to the existing manifold-union gate.

Six elongated candidates survived selection. Patches 9 and 14 failed topology;
100 slightly regressed held-out silhouette; 154 was inert; and 13 produced a
clearly implausible dangling filament in matched clay. Patch 76 alone passed.
Its native mesh has 259,443 vertices, 519,762 triangles, one component, and is
watertight and winding-consistent. Odd/even silhouette medians improve from
`0.878453`/`0.869144` to `0.878846`/`0.869740`.

Strict evaluation with the fixed `0.94` principal-axis calibration improved
symmetric error from `0.915300%` to `0.912871%`. After exact-500K decimation,
the verified native result scores `0.912773%` symmetric, `1.913435%`
candidate-to-HQ p95, and `3.149650%` HQ-to-candidate p95. Final export:

`artifacts/phoenix/fresh_video_run_v2/attach_silhouette_donor_patch76_pca094_final500k_20260721_001/model_500k_printable.stl`

- SHA-256: `AD8482478039454420940DF0CEBA8B190767E08D0C21018969B80B660A2FD695`
- 500,000 triangles; 249,562 vertices
- one component; watertight; winding-consistent
- MeshFix: `false`
- reconstruction input: no COLMAP and no Pi3X

The calibration tradeoff is material. Before axis calibration, patch 76
improves the full-resolution held-out silhouette median to `0.869740`; after
the HQ-favored `0.94` calibration, it falls to `0.817572`. Consequently the
printable above is the HQ-targeted checkpoint, while the uncalibrated native
mesh is retained as the production-silhouette variant. The result is a real,
visually credible topology gain but does not reach classical HQ parity.

A final relaxed-elongation pass tested patches 39, 56, and 69. Patch 56 failed
the final topology gate; 39 and 69 were watertight but changed neither odd nor
held-out silhouette medians at 256-pixel full-frame validation. They were not
strict-scored or promoted.

## Disjoint VGGT-depth-supported interior topology

`workers/select_depth_supported_donor_patches.py` addresses the silhouette
selector's interior-structure blind spot. It ray-casts the aligned masked donor
through persisted VGGT cameras and compares donor camera depth against the
original VGGT depth/confidence maps only within the production foreground.
Object-space cells require repeated odd-view support and bounded contradiction.
`workers/validate_depth_supported_donor_patches.py` then rechecks the exact
selected donor face identities on the disjoint even views.

The odd split retained 241,571 of 407,640 faces across 181 patches. Even-depth
validation retained 1,040 faces across 11 patches, and thin-geometry screening
reduced these to patches 89, 98, 140, 141, 161, and 176. All six manifold
unions were watertight and one component. Patch 89 alone produced a repeatable
additive strict gain with silhouette patch 76; the others were neutral or lost
under matched-sample screening.

Export ordering and tube radius were decisive. Global 524,244-to-500,000
decimation regressed to `0.913361%` by erasing the microscopic correction. A
narrow radius sweep selected `0.8` times donor spacing; `1.0` and `1.4` were
weaker and `1.6` failed topology. Pre-decimating the trusted carrier to 472,600
faces, adding patches 76 and 89 to reach 500,228, and trimming only 228 faces
retained the best gain. Final printable:

`artifacts/phoenix/fresh_video_run_v2/carrier472600_attach_silhouette76_depth89_m080_pca094_final500k_20260721_001/model_500k_printable.stl`

- SHA-256: `4B2CC44782E87749FCEF825140CF0B5A64D2EB491D37C3D744E99CCEBB2DE9A5`
- strict symmetric error: `0.911220%`
- candidate-to-HQ p95: `1.903913%`
- HQ-to-candidate p95: `3.155430%`
- 500,000 triangles; 249,526 vertices
- one component; watertight; winding-consistent; MeshFix `false`
- no COLMAP reconstruction and no Pi3X

The raw combined candidate leaves the full-resolution silhouette result
unchanged from patch 76: selection median `0.878846`, held-out median
`0.869740`, and held-out p10 `0.724705`. Matched clay shows no new filament,
blob, or surface grain. This supersedes the patch-76-only HQ-targeted STL but
does not resolve the global axis-calibration conflict or reach classical HQ
parity.

## Scale-1 clean-carrier donor rescore

For the production-valid scale-1 branch, the filtered masked ReconViaGen donor
was rescored against the newer clean patch-76 carrier. Odd-frame VGGT-camera
silhouette evidence selected 10,269 faces in 112 patches without COLMAP or HQ
input. Fourteen elongated patches passed preselection; two failed manifold
union and ten watertight isolated candidates reached the untouched even-frame
gate. Patch 17 won both splits and matched clay showed no new grain, spike, or
dangling filament.

The exact-500K native mesh scores `0.874551` selection and `0.869823` held-out
silhouette IoU medians. Evaluation-only HQ metrics are `1.067119%` symmetric,
`2.401191%` candidate-to-HQ p95, and `3.779278%` HQ-to-candidate p95. The
printable STL is:

`artifacts/phoenix/fresh_video_run_v2/recon_clean_patch76_newdonor_patch17_final500k_20260721_001/model_500k_printable.stl`

- SHA-256: `9EBE1C84C8B76A54CBBFDA2F531985B6967D78014D0A63CE2DCBD361A3D1C681`
- 500,000 triangles; 249,884 vertices
- one component; watertight; winding-consistent
- MeshFix: `false`
- production reconstruction: photometric + DA3 + MapAnything consensus,
  clean ReconViaGen carrier, and VGGT/mask-supported donor patches; no COLMAP

This replaces the prior clean patch-76 STL as the scale-1 surface-quality
checkpoint. It does not replace the separate balanced-geometry checkpoint or
complete the goal because the classical `0.2042%` control and its internal
framework remain substantially better.

Greedy addition of the next four silhouette-positive patches did not improve
the exact-500K tradeoff. Patch `17+41` increased held-out median IoU to
`0.870286`, but regressed symmetric error to `1.067841%`, candidate-to-HQ p95
to `2.410919%`, and held-out p10. It is rejected.

A clean-carrier VGGT-depth rerun selected 242,533 odd-split donor faces in 138
regions, then retained only 1,588 faces in five regions on disjoint even-depth
validation. Thin patches 51 and 55 could not pass the final manifold gate;
patch 73 did, but regressed symmetric error to `1.068290%`. An opt-in bounded
anchor-overlap control was added to diagnose disconnected tubes. At 10 radii,
patch 55 remained a separate watertight body; patch 51 intersected but remained
non-watertight through the 20-radius local limit. No depth patch is promoted.

That initial verdict was superseded by multi-anchor attachment. Exact nearest
surface targeting plus bridges from both PCA endpoints made patch 55 a valid
single-component, watertight strut. The production topology bracket accepted
only radius multiplier `1.2`; `0.8`, `1.0`, and `1.5` fragmented or opened the
mesh. Patch 51 remained invalid under all multi-anchor brackets.

Export ordering preserved the strut: pre-decimate patch 17 to 448,000 faces,
attach patch 55 to reach 500,052, then trim 52 faces. Final printable:

`artifacts/phoenix/fresh_video_run_v2/recon_clean_patch17_depthpatch55_endpoints_final500k_20260721_001/model_500k_printable.stl`

- SHA-256: `2CAFDD14CF556B21114BAC9785C2D6E25C559CEA4C37EDF1EDD59DEA3B80822F`
- symmetric HQ error: `1.066241%`
- candidate-to-HQ p95: `2.392730%`
- HQ-to-candidate p95: `3.777317%`
- silhouette selection/held-out medians: `0.874375` / `0.869585`
- 500,000 triangles; 249,838 vertices
- one component; watertight; winding-consistent; MeshFix `false`

This is the current clean geometry checkpoint. It improves every HQ distance
metric over patch 17, but the remaining gap to the `0.2042%` classical control
is still decisive.

## Resumed local-evidence ablations

The continuation tested exact MapAnything-supported patch identities and a
complete bounded census of the 20 elongated regions from the camera-aligned
12-view masked MASt3R proposal. Production selection remained disjoint and
COLMAP-free; HQ geometry was consulted only after topology and silhouette gates.

MapAnything patch `52` was a near-coincident sheet rather than a missing
component. Hard and feathered normal transfer, screened exact-face guidance,
and donor-plus-MapAnything consensus all remained watertight but traded a tiny
symmetric-mean gain for worse tails or held-out silhouette p10. Patch `132`
also regressed. No MapAnything geometry candidate is promoted.

Of the 20 MASt3R regions, 17 attached as material manifold additions. Patches
`7`, `30`, and `33` improved all four raw odd/even silhouette summaries. Patch
`33` failed the HQ balance gate. Patch `7` at `0.7` donor-spacing radius was the
best mean/coverage tradeoff after direct exact-500K trimming:

`artifacts/phoenix/fresh_video_run_v2/recon_clean_patch55_mast3r12_patch7_r070_directfinal500k_20260721_001/model_500k_printable.stl`

- SHA-256: `7852F2E6C8341D178842C233D40C4706ED7774899DFA265290D6E54E4D836D78`
- symmetric HQ error: `1.065434%`
- candidate-to-HQ p95: `2.408888%`
- HQ-to-candidate p95: `3.770840%`
- silhouette selection/held-out medians: `0.874673` / `0.869544`
- exactly 500,000 triangles; 249,808 vertices
- one component; watertight; winding-consistent; MeshFix `false`

The original patch-55 STL remains the balanced clean winner because it has the
better candidate-side p95 and slightly better held-out silhouette median. The
patch7-r0.7 STL is retained as the best clean mean/coverage Pareto artifact.

Implementation additions in this continuation include exact input-patch
identity preservation, patch-filtered and feathered normal transfers,
patch-filtered consensus transfer, exact donor-face guide extraction, attached-
component-only tube policy, per-component surface bridges, and detailed failed-
union topology reports. Targeted Ruff checks pass and the full suite reports
`97 passed`; the only warning is pytest's inability to create its cache on the
mounted workspace.
