# Patio Norte · original fictional floor demonstration

This separate **synthetic-only** fixture expands the minimal existing public
training examples into visually clearer, still nontechnical multi-sheet office
output. All solids, Tags, geometry and stationery are original fictional
teaching examples, not an actual site or building design. Wall gaps are not
specified openings; isolated light-themed squares and furnishing-themed boxes
are decorative authored geometry only, not equipment placement/design,
installation routing, loads, dimensions for engineering, building code,
circuit/pipe sizing, quantities or professional advice.

One IFC local SI floor has 12 wall segments enclosing an illustrative
16 × 9 m drawing extent and six isolated markers in each of two independently
selected views. A3 1:50 is fixed; no automatic rescaling.
Three separate explicit declarations use the same source/storey/frame:

- AR, 12 authored walls, section z=1.2 m, band 0–3 m, no context;
  architecture palette, A-101.
- EL, six isolated light-themed decorative squares; projection 0–1.2 m,
  plane 1.2 m, explicitly chosen AR context, electrical palette, E-101.
- EQ, six furniture-themed decorative boxes; projection 0–1.2 m,
  plane 1.2 m, explicitly chosen AR context, other palette, Q-101.
  EL and EQ each include six explicitly selected literal source Tags,
  with explicit bbox offset and 0.12 m text height (2.4 mm nominal at 1:50).

Neutral separately authored DXF stationery has editable title/code/revision/
scale/level/purpose fields, fixed paper viewport, and visible FICTICIO /
NO CONSTRUIR. Existing native workflow adds documentary draft warning.
The source generator writes originals and an **unconfirmed** source index
only; does not create a confirmed recipe, plan, drawing, approval or issue.
Run in a new local directory:

```sh
python scripts/generate_office_floor_demo.py --out /trusted/new-demo-input
```

Separate bounded synthetic-only QA command generates those same built-in
inputs, explicitly exercises the existing template review and exact native
plan confirmation and verifies actual produced ZIP independently. It does
not accept arbitrary input; it is not an operator confirmation shortcut.
No network, real model or professional approval.

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 timeout -k 3s 120s \
 python scripts/verify_office_floor_demo.py --out /trusted/new-demo-qa
```

Actual local witness: 3 DXF/PDF pairs, 96 AR lines, 120 EL (96 context +
24 primary) and 120 EQ (96 context + 24 primary), 12 literal Tags total.
Exact independent receipt byte equality. Separate actual DXF model-space
oracle checks every source hash/GUID/STEP/class layer, source literal extent,
axis-aligned perimeter and total perimeter length for each expected occurrence;
PDF text includes actual selected Tags, required title/code, scale and
synthetic/draft warnings. Rendered example inspected locally: exterior and
partition shapes appear distinct, markers and labels legible at the inspected
preview size. This is not a print/pixel equivalence or professional layout
guarantee. No raw real-project production output is checked into the repository. The separately reviewed static demo gallery packages only this original fictional witness in `frontend/public/demo/assets/patio/`, with exact artifact/source/receipt pins and PDF-derived raster visualizations. It is a prerecorded exhibit, not a live runner; see `STATIC_GUIDED_DEMO.md`.

## Explicit independent A/B revision witness (no selective reissue)

`--revision B` creates a new original fictional source independently from the
generator, without editing or opening A. A remains the default byte-identical
generator. The sole literal source change is the placement IfcCartesianPoint
for authored decorative marker DEMO-L03, +1 m local X, preserving all other
IFC STEP entity records and all root GUIDs. The same exact template, explicit
AR/EL/EQ view selections and context, A3 1:50, and declared local SI frame are
used. Only the EL sheet has an explicitly declared new revision DEMO-R1;
zeros or unchanged observations do not authorize a current revision.
No electrical engineering intent is represented.

```sh
python scripts/generate_office_floor_demo.py --revision B --out /trusted/new-B-input
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 timeout -k 3s 120s \
 python scripts/verify_office_floor_revision.py --out /trusted/new-AB-QA
```

The fixture-only QA creates and independently replays exact A and B plans,
explicit one-to-one AR↔AR, EL↔EL, EQ↔EQ pairing, and a read-only native plan
revision register. Prior and current bundle files, plan, pairing, report and
independently verified actual DXF/PDF archives/receipts are written separately.
The local proof also independently reverified the original previously
generated historical A archive against the reproduced A plan, with exactly
the same receipt, before fresh B generation.

Actual result:
- AR: 12 same observed selected endpoints, no changed literal view labels
  or presentation fields. EQ: 6 same, unchanged ordered AR context.
- EL: 5 same + 1 changed observed endpoints (DEMO-L03), same ordered AR
  context; emitted label bbox and actual anchor change, unchanged literal
  Tag; declared sheet revision changes. No omitted or abstained selected
  view records in these explicitly paired synthetic scopes.
- New B independently renders and verifies every sheet and source-tagged
  native LINE/TEXT entity; actual DXF comparison ignoring only original
  source hash shows exactly one changed endpoint identity and one label
  position; actual parsed PDF vector and word records agree for AR/EQ
  (not pixel/print equivalence), differ for EL.
- In the historical-A/fresh-B run all six raw artifact bytes differ.
  B DXF XDATA carries the current exact IFC SHA for **all** model entities;
  AR/EQ semantic equality is not current byte equivalence or copy permission.
  Actual checks reject this typed mixed A archive in the existing ordinary
  direct native reissue inspector and reject historical A as an actual
  current B archive. **No prior artifact has been retained as current.**
  B's independently verified archive has six freshly generated artifacts.

### Explicit capability gap and proposed contract

Existing mixed-native plan revision comparison is deliberately read-only.
The ordinary direct-IFC reissue path uses a different archive/schema
(`planos/...`, sheet-register, original direct config), and will not accept
typed `views/... ` native-draft archives. Do not reinterpret the ordinary
reissue format or rewrite source hashes to force compatibility.

A future **separate typed historical/current selective-review package**
would need, at minimum:

1. Exact A source/inventory/declaration/template/recipe/plan and actual A
   archive, independently verifying its source-bound receipt and every
   retained raw artifact; exact fresh B originals, plan and current
   independently verified outputs for changed/new scopes.
2. Explicit one-to-one view/sheet pairing and human-declared frame,
   compatible observed placement/unit/cut and authored identities. A
   historical reference candidate only when all selected emitted endpoints,
   explicit ordered context and each context's selected endpoints, labels
   (including positions), paper/scale/extents/template/native composition
   and sheet metadata reproduce. Missing/unpaired/omitted/ambiguous scopes
   abstain; neither equal geometry nor equality of a digest alone suffices.
3. Separate immutable `artifact_origin` binding each historical copied
   pair to A source/plan/archive member digests and receipt, plus distinct B
   scope-comparison evidence and explicit operator review. Old DXF bytes
   cannot be relabeled as B's exact source (their XDATA is A). Only truly
   regenerated current artifacts may claim B source origin. A distinct
   archive validator must independently replay both origins and reject
   rehashed or mismatched historical/current members. The existing typed
   single-source B verifier cannot accept A members.
4. Explicit per-sheet decisions for historical reference, regenerate,
   abstain or retirement-review-only; no automatic carry, deletion,
   source replacement, prior consent reuse, professional approval or
   issue/submission. A historical reference is not a current verified draft.

This is a contract proposal only, not an implemented archive assembly or
a claim of unaffected artifact reuse. The current supported workflow
reproduces all B sheets freshly after separately confirmed exact plan review.
