# Omega v1 artifact lineage

## Winning chain

Omega v1 is the following production-only chain:

1. VGGT-selected ReconViaGen seed-0 proposal supplies clean topology.
2. The largest clean watertight component is aligned using production geometry.
3. `fit_clean_topology_to_surface.py` fits that topology toward the bounded
   photometric + DA3 + MapAnything consensus surface using maximum displacement
   `0.012`, smoothness weight `5`, and magnitude weight `0.05`.
4. Silhouette-supported ReconViaGen donor patch 76 is attached.
5. The donor is rescored against the clean carrier; patch 17 is the only region
   that improves all silhouette summaries without clay damage.
6. Odd VGGT depths select internal donor faces and disjoint even VGGT depths
   validate exact identities. Patches 51, 55, and 73 survive; only patch 55
   produces the accepted structural addition.
7. The patch17 carrier is decimated to 448,000 faces.
8. Patch 55 is attached at `1.2` donor-spacing radius using exact nearest-surface
   targets, both PCA endpoints, and five-radius overlap. The union has 500,052
   faces, one component, watertight and winding-consistent.
9. The exporter trims 52 faces and writes the exact-500K normalized STL without
   MeshFix.

## Immutable identities

| Artifact | SHA-256 |
|---|---|
| Patch17 native carrier input | `185EFCE72C6D6AADD40685AA37BC061DEFCD2E6BB303A8D84D29B80125FB9B8D` |
| Even-validated donor archive | `3B6BC7C2C5D0DB998C68CED5D43821374D108D3F7B6AF12E41A7A51D61866CCC` |
| Predecimated 448K carrier | `1728FE239ECB721EE7579A0AE11835E6C8BEB4704BE3D604FA0D061EDB25F577` |
| Final printable STL | `2CAFDD14CF556B21114BAC9785C2D6E25C559CEA4C37EDF1EDD59DEA3B80822F` |
| Final native geometry | `2EFBA5B916CDE8284BE42A93CBD8F3D8A8A2D8E00C9DEDB734685FFD5769DBDA` |

The native PLY hash is the deterministic reconstruction identity. Binary STL
facet order can vary on a fresh serialization, so a reproduction may have a
different STL byte hash while retaining this exact native hash and identical
normalized geometry and topology.

## Production/evaluation boundary

No stage above uses COLMAP or the immutable HQ mesh/cameras. After the STL is
complete, `workers/compare_surface.py` may use the immutable classical assets
strictly as an evaluation ruler. They must never influence selection, fitting,
alignment, scale, attachment geometry, or export.

## Why this snapshot exists

Later experiments produced marginal scalar or silhouette changes and some
visually poor images. Those branches are intentionally absent from Omega v1.
This repository is the comparison anchor for deciding whether future changes
are genuine improvements or regressions.
