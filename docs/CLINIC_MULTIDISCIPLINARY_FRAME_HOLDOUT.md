# Same-project five-source IFC frame holdout: do not assemble

Actual BSI (2020) Medical-Dental Test Files, buildingSMART International,
**CC BY 4.0** (redacted real-building/simulated consultant files). All five
licensed IFC2X3 source byte hashes and exact predeclared research storey/
space STEP+GUID mappings are pinned by
`scripts/benchmark_clinic_multidisciplinary_frame.py`.
[Source and license](https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/9246c02f479e39f928ce11545f89c9b53023a932/IFC%202.3.0.1%20%28IFC%202x3%29/Medical-Dental%20Clinic).
Sources remain in their authorized local locations; no IFC, mesh, plan or
combined package is committed. Only aggregate diagnostics.

## Evidence

The research operator explicitly paired the known source-specific second
floor and four individual room STEP/GUID identities in architectural,
electrical and HVAC models (not auto-matched by name). The experiment
independently checked each source hash, unique exact source project/storey
identities, explicit SI units, native unit conversion factor, actual Model
context WCS, normalized placement matrix, and each selected control's
explicit unique aggregate ancestry. It generated bounded world-coordinate
meshes of only those authored IfcSpaces to compare XY vertex sets and
vertical extrema, without issuing any plans.

| Source | Length unit | Selected level label | Authored spaces | Frame/control disposition |
|---|---|---|---:|---|
| Architecture | m | Second Floor | 269 | Reference candidate only |
| Electrical | m | Level 2 | 266 | Three XY control comparisons pass; fourth and vertical envelope differ |
| HVAC | mm | Second Floor | 263 | Three XY control comparisons pass; fourth and vertical envelope differ |
| Structural | m | Second Floor | 0 | No authored room selection |
| Plumbing | mm | Level 2 | 0 | No authored room selection; prior full specialty draft abstained |

All five explicit primary 3D Model WCS matrices are identity. Normalized
selected-storey origin z is approximately 4.57m; maximum full-matrix
difference relative to architecture below 4.1e-12. This is diagnostic
agreement only, not a shared-world-frame certificate. All other source
project/storey GUIDs differ from architecture. Electrical and plumbing
share source project/storey GUIDs with each other, not with architecture.
Architecture and structural Model context TrueNorth are absent; electrical,
HVAC and plumbing use a different raw 3-component north declaration.
No missing/ambiguous north is interpreted or fabricated.

## Independent documentary controls

Three explicitly chosen room candidate pairs have exact same authored
Name and LongName across all three room-bearing sources. Their unique
projected XY vertex-set cardinalities are 38, 24 and 10, respectively.
Symmetric vertex-set Hausdorff distances relative to architecture are
less than 8e-14m in all six comparisons, far below the explicit diagnostic
tolerance 1e-6m. The three reference XY envelope centers form a
non-collinear triangle of area 168.38 m². However, each consultant space's
upper z envelope is **1.88m higher** than the architecture source. Those
are authored representation differences, not a finding of physical
interference or incorrect height.

The fourth deliberately tested same-room-name control is a strong
negative: architecture/electrical same exact Name and LongName, yet
XY vertex-set Hausdorff distance 3.0066m; HVAC same Name but different
LongName (open to below) and 12.5868m distance. These sampled controls
cannot establish room equivalence, ground truth or full model alignment.
Room placement origins themselves repeat the storey origin, not
independent XY anchors. Do not automatically choose or fit only successful
controls and ignore the disagreement.

## Decision

No coordinated five-source package or overlay was generated. Structural
and plumbing contain zero IfcSpace and cannot participate in the same
explicit authored-space selection; the existing dedicated specialty
operator explicitly excludes architectural output and the earlier BSI
plumbing full selected band abstained under its fixed geometry cap.
A model's same project documentation, level label, equal WCS or equal
GUID elsewhere does not authorize inferring spatial scope or alignment.

The positive three-control result justifies further **operator-reviewed**
frame anchor candidates, not automated source registration. The product
already has explicit common-coordinate confirmation and 3-anchor review;
a new automatic overlay based on frame metadata would weaken its
boundary. Future experiment should use genuine user-provided CAD/BIM
frame declarations or independently selected reviewed control points
for all participating sources, retain divergent controls in the report,
and preserve each native output. Never substitute absent scope or label
a partial/failed source as coordinated. No production changes proposed.

Reproduce locally with exact licensed inputs:

```bash
python scripts/benchmark_clinic_multidisciplinary_frame.py \
  --architecture /path/architecture.ifc --electrical /path/electrical.ifc \
  --hvac /path/hvac.ifc --structural /path/structural.ifc \
  --plumbing /path/plumbing.ifc > aggregate.json
```

Five sequential bounded Linux worker runs, each max 96 MiB source,
3 GiB virtual memory, 55 s CPU/75 s wall, max 10,000 vertices/control.
This is a pinned-source research benchmark, **not** a general source
validator. Aggregate execution evidence:
`scripts/benchmark_results/clinic_multidisciplinary_frame.json`.
