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
