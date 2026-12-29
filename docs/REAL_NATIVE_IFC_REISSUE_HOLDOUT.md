# Ordinary native IFC reissue, actual paired revisions: PDF endpoint gap

OpeningDesign Aalseth Residence, entire project team, **CC BY-SA 4.0**.
[License/attribution](https://github.com/OpeningDesign/Aalseth_Residence/blob/master/README.md),
[actual source A](https://github.com/OpeningDesign/Aalseth_Residence/tree/b39c36248d0c167eaf014ea25ca3af12ad074e17),
[actual source B](https://github.com/OpeningDesign/Aalseth_Residence/tree/70e393fddbe19b5e1679150c99327367d3f7b48c).
No source, titleblock, derivative model or native plan bytes redistributed.
Both exact local files fit ordinary 16 MiB per-source cap: 16,368,508 and
16,515,675 bytes, exact SHA in aggregate. No cropped source, rewritten
model or cap change. Office A3 stationery is the explicit synthetic test
template, not a real professional issue. Actual IFCs contain zero IfcSpace,
so room-anchor workflow is ineligible. Direct architectural source only.

Three predeclared research sections (BASEMENT, LR, 2ND FLOOR) have exact
same source project GUID, storey GUID/STEP/placement matrices, Model WCS,
explicit FOOT to metre 0.3048 in both actual revisions. Section is level
origin +1.2m, band origin to +2.4m, 1:200 A3. These are documentary cut
planes not containment/level completeness. Shared frame is research operator
declared, not source authority or georeferencing claim.

## Actual software outcome

Preliminary same-profile views showed all three sheet and canonical model
hashes changed. The 2ND FLOOR line count remained 2,803 but hashes differed.
Research operator explicitly declared B on all three. Actual first issue
35.92s, review preview 60.54s, confirmed export 62.67s. Three regenerated
sheets, exact prior/current source bindings, ZIP 374,361/378,064 bytes.
Zero unaffected artifacts: does not prove selective byte retention on this
real scope. Existing synthetic tests are the positive selective proof.

## Independent readback: failed full native vector proof

Every DXF line's GUID/STEP/class and source SHA independently matched
actual original IFC. Native editable fields and PDF title/revision/scale/
draft labels verified. PDF path occurrence and endpoint mapping to actual
native viewport failed on all six sheets at 0.02 PDF pt tolerance:

| Section | A DXF | A PDF | A matched | B DXF | B PDF | B matched |
|---|---:|---:|---:|---:|---:|---:|
| BASEMENT | 3417 | 3414 | 3411 | 3398 | 3395 | 3392 |
| LR | 4976 | 4971 | 4970 | 4934 | 4930 | 4929 |
| 2ND FLOOR | 2803 | 2802 | 2799 | 2803 | 2802 | 2799 |

Line count mismatch alone disproves full endpoint multiset verification.
Normal compiler uses legacy PyMuPDF Shape emission; dedicated IFC draft
already uses separate high-precision explicit move/line emission. This
holdout does not establish every mismatch's root cause. Existing manifest
limitations correctly do not promise full graphical PDF equivalence.
Actual ZIP exported, but independent end-to-end native vector proof
**failed**; no plot fidelity, design, approval or selective ROI claim.

Reproduce: `python scripts/benchmark_real_native_ifc_reissue.py /path/A.ifc /path/B.ifc`.
Exact aggregate: `scripts/benchmark_results/real_native_ifc_reissue.json`.
