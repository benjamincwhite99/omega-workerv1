# MapAnything route findings and next tuning

## Outcome

This route is a completed, reproducible COLMAP-free prototype. MapAnything
successfully produced per-view depth, confidence, intrinsics, and poses for all
48 frames while running offline. It also produced a watertight printable STL.

The current all-points MapAnything carrier is **not** the geometry winner. Its
strict surface error against the fixed `stage2_hq_500k` control is materially
worse than the current VGGT worker. Preserve the result because MapAnything is
fast and provides an independent pose/depth field, but use it next as a
selective donor or disagreement signal rather than as the complete carrier.

No COLMAP, CUMVS, or OpenMVS reconstruction was used. The fixed COLMAP camera
model was read only by the evaluator to align the candidate to the immutable HQ
control.

## Promising output 1

Printable MapAnything carrier:

`C:\Users\Ben\Desktop\3d Model Pipeline Worker\vggt-dsine-refiner\artifacts\phoenix\fresh_video_run_v2\carrier_mapanything_c010_20260720_002\carrier_printable.stl`

- SHA-256: `F3BE4ACC96583D6A9E0E9CFE7B9D65EB32C13F20753CD9D69947E87142B2BCE8`
- Size: 33,191,984 bytes
- Triangles: 663,838
- Components: 1
- Watertight: yes
- Winding consistent: yes

The surface used for the strict comparison is the 30-iteration Taubin-smoothed
native carrier:

`C:\Users\Ben\Desktop\3d Model Pipeline Worker\vggt-dsine-refiner\artifacts\phoenix\fresh_video_run_v2\mapanything_t30_20260720_001\carrier_taubin_30.ply`

- SHA-256: `730A46B21FE913637729E212ADC8175D824A73B1598A99E93E297AE618DEB0E6`

## What ran

The Apache checkpoint was loaded from the local cache and inference was forced
offline. The adapter fails closed if `HF_HUB_OFFLINE=1` is absent, if
`pycolmap` is installed in the inference environment, or if a `colmap` binary
is visible on `PATH`.

- MapAnything source commit:
  `c845b8f4f6cde0c20aecd87573656c3f69f5b2b0`
- Checkpoint: `facebook/map-anything-apache`
- Checkpoint SHA-256:
  `fa06c0fdccefc5048e072c85935d5789b1e36b307f3859033c17f9dcb9fd5201`
- Frames predicted: 48
- Frames used for carrier fusion: 47
- Frames skipped for insufficient support: 1 (`f_000048.png`)
- Persisted per-view observations:
  `artifacts/phoenix/fresh_video_run_v2/mapanything_predictions_20260720_001`

The observation NPZs contain the exact MapAnything grid and its corresponding
`depth`, calibrated and raw confidence, `intrinsic`, `camera_to_world`,
`world_to_camera`, object mask, internal mask, and final valid mask. Mask
alignment uses MapAnything's own crop/resize operation.

One historical report field under `settings.depth_source` says
`da3_vggt_conditioned`; that label was stale. The per-frame source fields are
authoritative and say `mapanything_apache_image_only`. The reporting code has
been corrected for future runs.

## Timing

Prepared-frame MapAnything measurements:

| Stage | Time |
|---|---:|
| Model load | 20.53 s |
| Inference | 7.68 s |
| Save 48 observation files | 9.19 s |
| Adapter total | 43.44 s internal, 54.09 s wall |
| Oriented carrier and repair | 57.72 s internal, 66.86 s wall |
| Taubin smoothing | 2.63 s |

The measured branch is roughly two minutes after frame and mask preparation.
It is easily compatible with the 15-20 minute product ceiling. A fresh
one-command video-to-STL timing has not yet been recorded for this branch.

## Strict HQ comparison

Evaluation report:

`artifacts/phoenix/fresh_video_run_v2/evaluation/mapanything_t30_hq500k_strict_20260720_002/report.json`

| Measurement | MapAnything | Current VGGT worker |
|---|---:|---:|
| Symmetric mean, fraction of HQ diagonal | 1.7734% | 1.1353% |
| Candidate to HQ p50 | 1.4116% | 0.8034% |
| Candidate to HQ p95 | 4.6330% | 4.0004% |
| HQ to candidate p50 | 1.0281% | 0.8570% |
| HQ to candidate p95 | 6.0516% | 3.3183% |

MapAnything standalone is about 56% worse on the symmetric metric. The visual
failure agrees with the metric: the surface is inflated and rough, and several
thin structures are merged or absent. More global smoothing is not the right
fix because it cannot restore missing topology.

The pose prediction itself is useful:

- Camera-center error p50: 0.9345% of reference path extent
- Camera-center error p95: 1.9735%
- Optical-axis error p50: 1.1309 degrees
- Optical-axis error p95: 2.2075 degrees

## Why this route remains promising

MapAnything gives three assets that are independent of VGGT: a second camera
trajectory, dense per-view depth, and a per-pixel confidence field. Even though
the globally fused carrier loses, those assets can identify areas where VGGT is
missing geometry and can reject donor geometry that is inconsistent across
views.

The promising use is therefore **confidence- and agreement-gated completion**:
keep VGGT as the trusted low-frequency carrier and admit MapAnything samples
only into unsupported gaps. This avoids letting MapAnything rescale or inflate
surfaces already supported by VGGT.

## Next experiment

Implement a MapAnything-to-VGGT similarity alignment derived only from their
two camera trajectories. Do not use the HQ reference cameras for production.
Transform MapAnything points and normals into the VGGT frame, then run a donor
selection branch with these initial gates:

- calibrated confidence at least `0.25`;
- distance from the VGGT base between `0.015` and `0.040` of the VGGT diagonal;
- at least 8 donor neighbors inside `0.010` of the diagonal;
- support from at least two MapAnything views;
- reject samples within 3 pixels of an object-mask edge;
- reject boundary samples whose normal differs from the nearest VGGT normal by
  more than 30 degrees.

The second experiment should be a two-of-three donor consensus: admit a gap
sample only when MapAnything and DA3 agree within `0.008` of the VGGT diagonal
and within 25 degrees in world-normal direction. This is more promising than
another standalone MapAnything Poisson reconstruction.

## Tuning ladder

Run each candidate in a new immutable output directory and stop as soon as a
topology gate fails.

1. Alignment ablation: trajectory Sim(3), then trajectory Sim(3) plus robust
   overlap-depth scale correction.
2. Confidence thresholds: `0.20`, `0.25`, `0.35`.
3. Gap bands: `0.015-0.035`, `0.020-0.040`, `0.020-0.050`.
4. Support gates: 6 neighbors at `0.010`, 8 at `0.010`, 10 at `0.012`.
5. Cross-view support: 2 views, then 3 views.
6. Only after donor selection improves: Taubin smoothing at 10, 20, and 30
   iterations.

Do not tune Poisson depth, global smoothing, or final triangle count first.
Those parameters can make the mesh look calmer without correcting the bad
samples that caused the HQ regression.

## Promotion gate

Retain a MapAnything-assisted candidate only if all are true:

- symmetric HQ error is below `1.1353%` on Phoenix;
- candidate-to-HQ p95 is below `4.0004%`;
- it remains watertight, winding-consistent, and one component;
- clay renders show no new inflation or grain;
- thin-structure coverage improves rather than merely thickening the object;
- the gain repeats on two additional ordinary-phone-video captures;
- fresh video-to-STL wall time remains below 15 minutes.

## Relevant code

- `workers/mapanything_infer.py`: offline, fail-closed observation adapter
- `src/vggt_dsine_refiner/oriented_carrier.py`: observation-to-oriented-point carrier
- `workers/selective_oriented_fusion.py`: base/donor gap selection prototype
- `workers/compare_surface.py`: evaluation-only HQ surface ruler
- `workers/download_with_rate_limit.py`: resumable downloads capped at 8 MiB/s by default

## 2026-07-21 route outcome and current entrypoint

The tuning ladder above has been executed. Standalone MapAnything remained a
loser, and strict point-by-point MapAnything consensus rejected useful DA3
coverage. Soft local MapAnything support was retained as selection evidence,
but neither another global Poisson solve nor locally attached implicit tubes
restored the HQ control's missing thin framework.

The current best production candidate stays COLMAP-free and instead uses:

1. selective VGGT plus DA3 candidate C as the low-frequency carrier;
2. bounded DSINE orientation transfer;
3. VGGT-camera direct multiview photometric depth refinement from the original
   RGB frames, transferred onto the fixed carrier with five-pass graph
   smoothing; and
4. a final bounded differentiable silhouette fit selected on odd frames and
   validated on all 24 untouched even frames.

Current printable:

`artifacts/phoenix/fresh_video_run_v2/diff_silhouette_photometric_s5_i160_d002_pca094_final500k_20260721_001/model_500k_printable.stl`

- SHA-256: `B74848033C85109A5641CBE6739C4BD0A77206CEE896372D3ED3B7F7DA63F86B`
- symmetric HQ-diagonal error: `0.915300%`
- candidate-to-HQ p95: `1.925313%`
- HQ-to-candidate p95: `3.137179%`
- triangles: exactly `500,000`
- vertices: `249,610`
- one component, watertight, winding-consistent
- MeshFix during final export: not used
- reconstruction manifests: `colmap_used: false`

The untouched even-view median silhouette Dice improves from `0.928726` to
`0.929049`. Matched clay renders show no visible regression. This supersedes
the original MapAnything next-experiment instructions as the resume point, but
does not complete the HQ-parity goal: the remaining error is structural and
requires production-evidence recovery of missing thin branches.

Hard boundaries for the next session: do not execute COLMAP, do not use Pi3X,
do not promote a lower scalar score when clay views become grainier, and do not
replace the carrier with a uniform binary-SDF reconstruction.

Detailed ablations, rejected routes, and exact artifact lineage are recorded
in `docs/STL-QUALITY-TUNING-2026-07-20.md`.

## 2026-07-21 VGGT-selected topology-proposal follow-up

A cached `Stable-X/trellis-vggt-v0-2` ReconViaGen checkpoint was tested as a
COLMAP-free topology prior. Views are chosen only by farthest-point sampling
of persisted VGGT camera centers. The worker rejects Pi3X and records both
`colmap_used: false` and `pi3x_used: false`.

The unmasked 12-view, seed-0 proposal is clean and watertight after selecting
its largest component, but is semantically simplified. Geometry-only PCA plus
scale-locked rigid ICP gives `0.76418%` symmetric agreement with the trusted
carrier. Standalone strict HQ error is `1.137584%`; it is not a replacement.

Screened graph-Laplacian transfer was added to harvest only low-frequency
normal guidance while preserving the carrier's exact 500,000 faces. The best
unmasked setting (`0.002` cap, Laplacian weight `500`, magnitude screen `0.25`)
keeps native area effectively stable and improves strict error from
`0.915300%` to `0.910644%`. It is not promoted because the production-blind
held-out silhouette IoU median regresses from `0.869144` to `0.867375`.
Per-vertex transfers with nominally better `0.902622%` strict error remain
rejected because matched clay is visibly rough and native area inflates.

Supplying the persisted foreground masks as RGBA avoids ReconViaGen's internal
segmenter and materially improves semantic anatomy: talons, perch grip,
separate feathers, and the dish/stand are present. The first masked proposal is
not printable (five components and open gaps) and scores `1.244223%` against
HQ. Its screened transfer also loses (`0.930691%`). A quality-filtered masked
rerun excludes production-blind outlier frames `19`, `20`, `24`, and `48`; it
is watertight but has 21 components. Its raw artifact is:

`artifacts/phoenix/fresh_video_run_v2/reconviagen_vggtfps12_masked_filtered_s0_20260721_001/model_raw.ply`

The filtered proposal still requires geometry-only alignment, largest-component
isolation, matched clay review, and strict evaluation. The current promoted
printable remains the `B748...F86B` checkpoint above until that branch passes
all topology, visual, silhouette, and strict gates.

## 2026-07-21 selective topology recovery and new checkpoint

The filtered masked proposal was aligned using only geometry, reduced to its
largest component, and fitted to the persisted VGGT silhouettes. It remained
too far from the control as a standalone reconstruction (`1.430775%` strict
symmetric error after the production-blind transform), so it was used only as
a topology donor.

`workers/select_silhouette_donor_patches.py` rasterizes the trusted carrier and
donor through persisted VGGT cameras. Odd frames select object-space cells
where the donor fills foreground missed by the carrier without introducing
background contradiction; even frames remain untouched for validation. Of six
elongated supported patches, patch 13 was rejected because matched X clay
exposed a dangling filament. Patch 76 is visually integrated in X/Y/Z clay and
improves both odd and untouched-even silhouette IoU medians:

- odd median: `0.878453` to `0.878846`;
- even median: `0.869144` to `0.869740`;
- even p10: `0.724457` to `0.724705`.

After the same fixed `0.94` principal-axis calibration used by the strict HQ
ruler and exact-500K retessellation, the new HQ-targeted printable is:

`artifacts/phoenix/fresh_video_run_v2/attach_silhouette_donor_patch76_pca094_final500k_20260721_001/model_500k_printable.stl`

- SHA-256: `AD8482478039454420940DF0CEBA8B190767E08D0C21018969B80B660A2FD695`
- symmetric HQ-diagonal error: `0.912773%`
- candidate-to-HQ p95: `1.913435%`
- HQ-to-candidate p95: `3.149650%`
- exactly `500,000` triangles and `249,562` vertices
- one component, watertight, winding-consistent
- MeshFix during final export: not used
- production stages: `colmap_used: false`; Pi3X was neither executed nor used

This supersedes the `B748...F86B` file as the HQ-targeted checkpoint: symmetric
error improves by `0.002527` percentage points and the candidate-to-control
p95 improves, while reverse p95 regresses by `0.012471` percentage points.
The raw patch-76 mesh remains the production-silhouette checkpoint because the
HQ-favored axis calibration lowers the full-resolution even-view silhouette
IoU median to `0.817572`. The uncalibrated patch is therefore preserved at
`attach_silhouette_donor_patch76_20260721_001/carrier_local_tubes_native.ply`.
This scale conflict is explicit; neither variant establishes HQ visual parity.

## 2026-07-21 disjoint VGGT-depth topology follow-up

Silhouette selection cannot validate structure whose projection stays inside
the carrier outline. `workers/select_depth_supported_donor_patches.py` now
ray-casts the aligned masked ReconViaGen donor through persisted VGGT cameras
and scores visible donor faces against the original foreground-bounded VGGT
depth and confidence maps. Odd views select; the separate
`workers/validate_depth_supported_donor_patches.py` gate uses only even views.
Neither worker accepts COLMAP or Pi3X input.

The permissive odd split retained 241,571 donor faces in 181 regions. Even-view
validation reduced this to 1,040 faces in 11 regions; the thin-structure gate
left six. Patch 89 was the only additional region that improved the strict
ruler when combined with silhouette patch 76 without changing full-frame
silhouette metrics. Matched X/Y/Z clay remains visually stable.

Directly decimating the combined 524,244-face mesh erased this small gain. The
successful export reverses the order and uses the best topology-safe patch-89
radius (`0.8` times donor spacing): decimate the trusted carrier to 472,600
faces, manifold-union patches 76 and 89 to reach 500,228 faces, then trim only
228 faces. The new HQ-targeted printable is:

`artifacts/phoenix/fresh_video_run_v2/carrier472600_attach_silhouette76_depth89_m080_pca094_final500k_20260721_001/model_500k_printable.stl`

- SHA-256: `4B2CC44782E87749FCEF825140CF0B5A64D2EB491D37C3D744E99CCEBB2DE9A5`
- symmetric HQ-diagonal error: `0.911220%`
- candidate-to-HQ p95: `1.903913%`
- HQ-to-candidate p95: `3.155430%`
- exactly `500,000` triangles and `249,526` vertices
- one component, watertight, winding-consistent
- MeshFix during final export: not used
- reconstruction stages: `colmap_used: false`; Pi3X was not executed or used

Relative to the patch-76 printable, symmetric error improves by `0.001553`
percentage points and candidate-to-HQ p95 improves by `0.009522`; reverse p95
regresses by `0.005780`. The uncalibrated combined mesh preserves patch 76's
odd/even silhouette medians exactly at `0.878846`/`0.869740`. The previously
documented axis-calibration tradeoff remains, so HQ parity is still incomplete.

## 2026-07-21 MASt3R sparse-alignment follow-up

The initial eight-view PCA/ICP placement was wrong; its `0.044869` selection
and `0.042381` held-out silhouette scores are not representative of MASt3R.
Reflection-free similarity fitting of corresponding MASt3R and persisted VGGT
camera centers corrected the placement. The eight-view proposal then reached
roughly `0.667` silhouette IoU, but was still not competitive with the carrier.

A higher-coverage 12-view masked `swin-3` alignment used frames
`1, 4, 6, 11, 16, 21, 27, 32, 35, 38, 41, 45` and excluded outlier frames
`19, 20, 24, 48`. It produced 72,772 confidence-filtered oriented points in
83.7 seconds at 3.05 GiB peak VRAM. Camera-center alignment had `0.8579%`
median and `1.5169%` p95 residual relative to the VGGT path diagonal. Its
depth-10 repaired Poisson surface was best at scale `1.15`, with `0.713340`
selection and `0.703603` held-out median IoU. That remains far below the
trusted carrier, so it is rejected as a replacement.

Donor-only harvesting also failed to improve the accepted checkpoint. Odd-view
silhouette selection found 39 regions; patches 1, 2, 14, and 15 passed basic
topology and split-view silhouette checks. Patch 14 was the strongest local
candidate. Direct exact-500K export scored `0.911952%` strict symmetric error;
predecimating the carrier before attachment produced an exact-500K,
one-component, watertight result at `0.912692%`. Both are worse than the
accepted `0.911220%` STL and are rejected.

An experimental dense export interpolated the optimized 8-pixel core-depth
grid onto a 4-pixel anchor grid while retaining MASt3R's canonical per-pixel
depth ratios. Only 19 canonical pixels across all 12 views required nearest
positive-depth repair. The run succeeded with 69,830 oriented points, but its
best scale-1.15 Poisson surface regressed to `0.674399` selection and
`0.678759` held-out median IoU. Dense interpolation therefore smooths away
useful shape and is closed without donor extraction.

A final 20-view coverage bracket tested whether the measured 8-to-12-view gain
continued. It used 120 directed pairs, retained 84,841 oriented points, took
125.5 seconds, and peaked at 3.14 GiB VRAM. Instead, camera-path coherence
regressed to `1.2975%` median and `1.9288%` p95 residual. The watertight
depth-10 Poisson surface peaked at scale `1.25` with only `0.644363` selection
and `0.638380` held-out median IoU, then declined. It is rejected before donor
selection. MASt3R is now exhausted across 8-view, 12-view, dense-12-view, and
20-view configurations.

No MASt3R variant is promoted. No reconstruction or production stage used
COLMAP or Pi3X; VGGT cameras and the existing HQ mesh were used only as
production-blind alignment/evaluation rulers. The accepted printable at this
point in the experiment was:

`artifacts/phoenix/fresh_video_run_v2/carrier472600_attach_silhouette76_depth89_m080_pca094_final500k_20260721_001/model_500k_printable.stl`

SHA-256 was
`4B2CC44782E87749FCEF825140CF0B5A64D2EB491D37C3D744E99CCEBB2DE9A5`.

## 2026-07-21 resumed exact-patch experiment

The masked ReconViaGen donor was rescored with exact input patch identities
instead of allowing duplicate face samples to overwrite `patch_id`. MapAnything
camera alignment used only its 48 common observations against persisted VGGT
cameras; camera-center path error was `2.4199%` at p95. Exact input patches
`52`, `55`, `51`, and `132` passed the independent score; `73` did not.

Patch `52` was the strongest MapAnything-supported region: median soft agreement
`0.812818`, supported fraction `0.998839`, attachment fraction `1.0`, and 861
original donor faces. Exact-face extraction showed that the proposed region was
a 92,906-triangle near-coincident surface with a `6.14e-8` bridge gap, plus tiny
degenerate islands. It was therefore not a missing branch suitable for tube
union. Bounded normal transfer, feathered transfer, screened surface guidance,
and direct donor-plus-MapAnything consensus were all topology-safe but failed
the balanced gate. The best hard scalar transfer reached `1.064973%` symmetric
error while worsening both p95 tails; the feathered consensus candidate also
lowered held-out silhouette p10 and was rejected before HQ evaluation.

This closes the current MapAnything geometry branch without abandoning the
model. MapAnything remains valuable as an independent support/contradiction
field and already helped validate patch `55`; its present depths are not
accurate enough to replace measured multiview surface geometry or to authorize
large coincident-sheet transfers. Future use should operate on repeat-view
photometric correspondences or per-ray uncertainty, not another global
MapAnything mesh.

## 2026-07-21 optical-flow multi-anchor recovery and new checkpoint

The existing 10,535-point DIS optical-flow triangulation had previously been
tested only against the clean ReconViaGen carrier, using the older single-anchor
attachment behavior. It was rescored against the stronger patch-76 plus
depth-89 geometry carrier. This is production-only evidence: triangulation uses
persisted VGGT cameras, forward/backward flow, input masks, VGGT depth, and
confidence. No COLMAP or Pi3X input is accepted.

Relaxed odd-view discovery retained 205 alpha-surface faces in 22 regions.
Nine elongated regions passed the thin-structure prefilter. Exact
carrier-surface bridges from both PCA endpoints plus attached-component
filtering made all nine unions one-component, watertight, and
winding-consistent. Split-view screening advanced patches 8 and 19. Patch 8
lost the strict 100K screen. Patch 19 was nearly neutral at the original
`0.004`-diagonal radius cap, so a genuine thinner-radius bracket was run.

At a `0.0025`-diagonal maximum radius, patch 19 improved both odd and untouched
even silhouette medians. Export-order preservation then decimated the accepted
raw carrier to 496,500 faces, reattached patch 19 to reach 500,302 faces,
applied the fixed `0.94` principal-axis calibration, and trimmed only 302 faces.
The raw pre-calibration candidate scores:

- odd median/p10: `0.878699` / `0.803227`;
- even median/p10: `0.870252` / `0.724794`.

The new HQ-targeted printable is:

`artifacts/phoenix/fresh_video_run_v2/carrier496500_attach_optflow19_endpoints_maxr0025_pca094_final500k_20260721_001/model_500k_printable.stl`

- SHA-256: `A8A08E5E8684200A9B52D9CDAC6424AA4F67F2C9C90D9AF3BC8AAA939A731D15`
- symmetric HQ-diagonal error: `0.910598158%`
- candidate-to-HQ p95: `1.903260704%`
- HQ-to-candidate p95: `3.149252406%`
- exactly `500,000` triangles and `249,526` vertices
- one component, watertight, winding-consistent
- MeshFix during final export: not used
- production stages: `colmap_used: false`; Pi3X was not executed or used

Relative to `4B2CC...E9A5`, symmetric error improves by `0.000622120`
percentage points, candidate-to-HQ p95 improves by `0.000652775`, and
HQ-to-candidate p95 improves by `0.006177252`. Matched X/Y/Z clay shows no new
filament, blob, silhouette thickening, or grain. This supersedes the
`4B2CC...E9A5` STL as the accepted HQ-targeted checkpoint. HQ parity remains
incomplete because the large reverse tail and missing internal framework are
still far from the classical control.

The remaining near-neutral attachments were also HQ-screened. Patches 5, 6,
12, and 21 lost the balanced geometry gate. A thinner patch 9 improved the
100K symmetric screen to `0.930012%`, but slightly lowered held-out silhouette
median/p10 and had worse p95 tails than patch 19. Combining patches 9 and 19
reached `0.929228%` at 100K, but both p95 tails regressed relative to patch 19
alone and held-out silhouettes also slipped. The combination is rejected; do
not replace the balanced `A8A08E...31D15` checkpoint with the lower scalar.

## 2026-07-21 cross-offset optical-flow consensus closure

The successful patch-19 result came from the original offset-2, width-259 DIS
triangulation. To test whether it had missed repeatable thin structure, three
independent higher-resolution triangulations were added at temporal offsets 1,
3, and 4. The four runs retained 37,465, 10,535, 8,875, and 4,305 oriented
points respectively. `workers/consensus_oriented_evidence.py` admitted a point
only when at least two independent runs agreed within `0.012` robust scene
diagonal and 45 degrees of normal direction. The immutable consensus contains
43,861 voxel-averaged points: 19,687 supported by two sources, 15,971 by three,
and 8,203 by all four.

Alpha surfaces 2, 3, and 4 produced 31,645, 14,905, and 10,626 faces before
silhouette selection. Odd-view discovery plus the existing thin-structure gate
left 37, 24, and 29 attachment candidates. The new deterministic
`workers/match_donor_patch_sets.py` then matched their centroids and principal
directions across alpha levels. Its report found 18 repeated spatial groups,
including four present at all three alpha levels:

`artifacts/phoenix/fresh_video_run_v2/optflow_consensus_patch_matches_r008_a45_20260721_001/report.json`

- report SHA-256: `96AF630EBA8951A7F3B39556AE5FFFF4A7EF4130AB2483495D75302DF7E46B27`
- consensus NPZ SHA-256: `6E1C1856B389C52E051DE0CADF8D9C98D9CA2BA54CFFC27F917D873F7FD4281C`
- production metadata: `colmap_used: false`, `pi3x_used: false`

Ten representative repeated regions were attached individually to the raw
patch-19 carrier with exact surface endpoints, attached-component filtering,
and a `0.0025`-diagonal radius cap. All were one-component, watertight, and
winding-consistent. Three-level group 2 (alpha-2 patch 33) was the only first
batch candidate to improve odd median and p10 while leaving both even metrics
unchanged. It nevertheless lost the matched 100K HQ screen: symmetric error
rose from `0.929460633%` to `0.930285758%`, candidate-to-HQ p95 from
`1.910909508%` to `1.915271889%`, and HQ-to-candidate p95 from `3.171121509%`
to `3.174532253%`.

The largest two-level recurrence, group 15, improved odd median/p10 and even
median, but reduced even p10. Radius brackets at `0.0020` and `0.0015` did not
remove that regression. The thinnest version also lost the HQ screen at
`0.930509989%` symmetric and `3.185538892%` HQ-to-candidate p95. The high-gap
group 11 was worse still at `0.934339631%` symmetric. The cross-offset
consensus branch is therefore closed with no promotion. It is useful evidence
that the repeated optical-flow structures are real, but tube attachment adds
surface in the wrong HQ locations or thicknesses. The accepted exact-500K STL
remains `A8A08E...31D15`.

## 2026-07-21 persistent multi-view edge-track closure

The previously triangulated persistent-edge artifact was rescored against the
stronger raw patch-19 carrier instead of its original clean ReconViaGen
carrier. It contains 378 retained points in 16 clusters, with four-frame median
support, `20.9569` degrees median maximum ray angle, `1.2163` pixel
reprojection p95, and `0.03351` relative-depth-error p95. Fourteen clusters
passed the current thin-structure gate. The source artifact is:

`artifacts/phoenix/fresh_video_run_v2/persistent_edge_tracks_w518_s2_v4_c015_m6_20260721_001/persistent_edge_patches.npz`

- SHA-256: `2AC6BB95BFBD2CFC09DC0487F06F6E606C2D203E9B648EB4B28096354D9D217F`
- triangulation inputs: original video RGB, masks, persisted VGGT cameras,
  depths, and confidence only
- production metadata: `colmap_used: false`, `pi3x_used: false`

Eleven high-support or high-elongation clusters were rebuilt individually with
the newer exact carrier-surface, dual-PCA-endpoint attachment and
attached-component filtering. Every produced candidate was one-component,
watertight, and winding-consistent. Patches 14 and 15 were the only balanced
silhouette advances at a `0.0020`-diagonal radius cap; each improved odd p10
from `0.803227` to `0.803434` while leaving odd median and both even summaries
unchanged.

Patch 15 improved the 100K HQ-to-candidate p95 from `3.171122%` to
`3.167530%`, but symmetric error worsened from `0.929461%` to `0.930762%` and
candidate-to-HQ p95 worsened from `1.910910%` to `1.911578%`. A `0.0015`
radius improved odd p10 further to `0.803485` and reverse p95 to `3.166191%`,
but made symmetric and forward p95 worse. Patch 14 behaved similarly:
reverse p95 improved to `3.168282%`, while symmetric worsened to `0.930138%`
and forward p95 to `1.918589%`. Its thinner bounded-grid bracket lost the even
silhouette split and stopped before HQ evaluation.

The persistent-edge tube branch is closed with no promotion. It independently
confirms small missing structures at patches 14 and 15, but cylindrical union
is not the right surface model: it recovers a small part of the HQ reverse tail
while adding more unsupported forward surface. Preserve the evidence for a
future curve/sheet or local remeshing method. The accepted exact-500K STL
remains `A8A08E...31D15`.
