# Synthetic two-level all-discipline documentary contract

Actual existing `/api/v1/plan-compiler/contract/{preview,generate,compare,regenerate}`
ASGI APIs exercised with one synthetic two-level explicitly authored contract.
The historical 10-role fixture: architecture, structure, electrical,
alcantarillado, agua potable, HVAC, residuos, aguas lluvias, incendios, otra.
Only literal polyline coordinates and labels, no inferred routing, sizing,
engineering, geometry validation or approval.

- Initial A: 20 sheets (10 per level), 40 DXF/PDF artifacts. Independently
  verified 76 native DXF modelspace entities with exact declared XDATA
  source reference/operation SHA/contract SHA, layer and geometry/text;
  116 PDF line occurrences and 38 labels checked against independent
  expected mapping of declared points; per-artifact manifest SHA checked.
- A→B: two explicit specialty changes (L1 electrical polyline, L2 waste
  label) within the same level frame. Exactly two sheets regenerated, 36
  unchanged prior artifact byte references preserved in independent test
  overlay. New delta 8 DXF entities, 12 PDF lines and 4 labels rechecked.
- B→C: one L1 architecture polyline changed, affects architecture and every
  dependent specialty sheet **on L1 only**. Exactly ten L1 sheets regenerated,
  all 20 L2 artifact bytes in test overlay remain unchanged. 38 DXF entities,
  58 PDF lines and 19 labels independently checked.
- C→D: explicit removal of L2 `otra` operations flagged
  `removed_sheet_review`; no delta drawing and no prior file silently deleted.
- Frame scale change marked all 20 sheets to regenerate and old confirmation
  returned 422. Report diff SHA and file hashes verified.

**Existing-product boundary:** the explicit documentary contract API
produces full initial package and selective **delta-only ZIP**, not the
anchor IFC/native-template issue-assembly schema. The independent test
overlay proves unchanged prior artifact bytes can remain referenced and
that the delta does not contain them; it is not an integrated product
assembly, no new package/issue generated or implied. A downstream user
still must use the delta explicitly and retain appropriate prior revisions.
The existing native/anchor assembly is a different contract. This is useful
evidence of a genuine product gap, not a native compiler failure.

Reproduce with `python scripts/benchmark_all_discipline_contract.py`.
Aggregate `scripts/benchmark_results/all_discipline_contract_synthetic.json`.
No externally authored source, actual engineering artifacts, real human
time/ROI or technical approval asserted; no generated plans persisted.

## Fixed historical fixture vs expanded synthetic roles

The archived counts/hash observations above refer to the explicit historical
10-role fixture, preserved unchanged in scope. It is not a dynamic enumeration
of every role admitted by future compiler versions. `python
scripts/benchmark_all_discipline_contract.py` retains that exact fixture and
its assertions. The separate `--expanded-14` mode explicitly adds
`calefaccion`, `ventilacion`, `gas` and `telecomunicaciones`, retaining HVAC;
its initial expected inventory is 28 sheets / 56 artifacts (108 DXF entities,
164 PDF line occurrences and 54 labels), with 52 unchanged prior artifacts
for the two-sheet specialty delta, and 14 L1 sheets / 28 unchanged L2
artifacts for the L1 architecture delta. This is a synthetic explicit
contract exercise, not a claim that all specialties were engineered or that
14 independent IFC sources can be combined (the ordinary input cap is unchanged).
No historical benchmark artifact or recorded observation is rewritten.
