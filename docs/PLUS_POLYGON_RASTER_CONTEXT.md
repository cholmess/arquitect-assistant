# Experimental local raster context for an explicit polygon scenario

The existing local raster permission/read/decode workflow also supports the
verified explicit polygon scenario. A parent must supply the current, fully
verified ready report's exact geometry, source status `operator_declared` and
the verified raw report SHA-256. Synthetic examples, blocked results and
stale/replaced scenarios do not retain access. The child independently
rechecks the geometry/accepted footprint and uses the existing local-only
image reader (one authorized PNG/JPEG, 5 MiB / 4096 × 4096, bounded pixels).
The raw image stays in volatile browser memory; there is no network request,
map service, persistence, export or location inference.

Three correspondence pairs are explicitly entered in local metres and natural
image pixels. Each local point must lie within or exactly on the declared
simple parcel polygon, tested with exact decimal/integer winding and edge
predicates; the bounding rectangle is not a membership test. Concave notches
are outside. Two anchors determine a direct similarity (positive scale,
rotation and translation, no reflection); the separately entered third
control checks residual only. The two coordinate domains use right/down axes
as in the existing local schematic, not north or geographic coordinates.
No tolerance is used for parcel membership; typed polygon controls whose
decimal precision would round to a different Number are rejected.

The unchanged parcel and accepted footprint are projected by the same
transformation. Every vertex of each shape must fit the actual raster, no
clipping, no moving/optimizing the input to fit; unused corners of an
imaginary bounding box are not projected. A blocked result has no transform
or projected shape. Permission/replacement/source scope changes revoke the
bitmap, controls and overlay; delayed decode is invalidated.

Pure helper `registerPlusPolygonContext` accepts explicit image dimensions,
`parcelVerticesM`, `footprintVerticesM`, three `localPointsM` and
`imagePointsPx`, and `tolerancePx`. Both 3–100-vertex simple local rings
must be on the same explicit mm grid, with the footprint strictly inside the
parcel. Geometry validation is not a proof of parcel location or a professional
design, and the registration proves only compatibility of manual control
pairs within tolerance. No georeference, survey, cadastral boundary or
legal/technical/site claim.
