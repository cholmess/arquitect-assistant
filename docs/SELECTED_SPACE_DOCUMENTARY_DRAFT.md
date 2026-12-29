# Local partial specialty draft for explicitly selected authored spaces

Experimental successor to the exact source space membership worklist.
The existing full-storey and expanded storey geometry routes/defaults are
unchanged. This is a **local operator-only** request and distinct manifest
schema, deliberately not accepted by the existing full-storey comparator
or receipt as the same scope. Even rehashed full-schema relabels with
partial-only inventory reasons or surviving native DXF partial-scope
declarations are refused. This cannot authenticate a coherently rewritten
archive; the full comparator does not reread original IFC or PDF vectors.
No new API ingress or storage.

1. Generate the exact-source worklist with `scripts/space_membership_worklist.py`.
2. Read its authored space rows and select **1–4 exact GUID + STEP** pairs
   on one exact level with unique explicit ancestry. Declare a projection/
   section plane and band, scale, paper and specialty just as for the
   existing dedicated geometry operator.
3. Save an explicit request JSON:

```json
{
  "schema": "selected-space-draft-request/v1",
  "worklist_sha256": "<exact worklist digest>",
  "spaces": [{"guid": "<exact authored space GUID>", "step_id": 123}],
  "confirm_partial_space_scope": true,
  "geometry_config": {
    "schema": "large-specialty-storey-spaces-draft/v1",
    "storey_guid": "<exact source storey GUID>",
    "storey_step_id": 42,
    "level": "Operator alias",
    "discipline": "electricidad",
    "mode": "projection",
    "section_z": 1.5,
    "band_bottom": 0,
    "band_top": 3,
    "scale": 100,
    "paper": "A2",
    "confirm_explicit_storey_scope": true,
    "confirm_explicit_space_ancestry": true
  }
}
```

4. Generate using exact original IFC bytes:

```bash
python scripts/selected_space_draft.py source.ifc \
  --source-sha256 <exact source hash> --request selection.json --output partial.zip
```

CLI uses bounded regular files, refuses FIFO/symlink inputs, and creates
a new private 0600 output without overwrite.

The bounded geometry worker independently regenerates the original worklist
from the supplied source, compares its exact digest and resolves every
selected space and its direct eligible membership. Absent/duplicate space,
cross-level selection, stale worklist, invalid ancestry, unresolved
containment declarations that target any selected space, or an empty
selected scope refuse the whole request. Selected members at other spaces
are never implicitly included. A parent space is not a recursive selection
of child spaces. Direct storey members and other rooms are excluded.
All nonopening elements remain accounted in the manifest; selected members
without drawable lines are explicitly omitted, and each selected space
must emit at least one path. The existing output/mesh limits remain.

Native PDF and DXF paper space visibly state **PARTIAL SPACES STEP** and
**PARTIAL MEMBERS ONLY - NO ROOM COVERAGE**; the worker rereads these
exact generated declarations in both native artifacts before delivery
(no print/render proof). The manifest binds full
space GUID/STEP and ancestry evidence, the original request, source hashes
and actual native artifact hashes. Selected element meshes are *not*
clipped to room boundaries; they can extend beyond the room. There is no
claim of visible surrounding context, completeness, geometry validity,
system membership, circuit/route design, clashes or professional approval.
No source rewrite, auto selection, raw storage or publication.

## Actual holdout

BuildingSMART BSI Medical-Dental (2020) electrical IFC, **CC BY 4.0**:
[original source directory, pinned](https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/9246c02f479e39f928ce11545f89c9b53023a932/IFC%202.3.0.1%20%28IFC%202x3%29/Medical-Dental%20Clinic).
Redacted real-building/simulated consultant data. Exact 6,800,204 bytes,
SHA-256 in aggregate. No source or native outputs committed.

The benchmark chose the largest directly populated authored space on
the explicitly declared Level 2 only to exercise a substantive partial
scope (not a product automatic selection). Same exact IFC, level, frame,
4.57–9.25m band, scale 200 and A2 projection in both sequential runs:

| Evidence | One authored space | Full direct + spaces level |
|---|---:|---:|
| Selected and included elements | 36 | 936 |
| Selected omissions | 0 | 0 |
| Evaluated mesh triangles | 21,242 | 188,866 |
| DXF/PDF line occurrences | 1,134 | 10,894 |
| Geometry generation including membership replay | 4.50 s | 29.72 s |
| ZIP bytes | 56,641 | 269,257 |

Independent native DXF/PDF vector endpoint oracle and source containment/
ancestry checks passed both outputs; **all 36 selected elements have the
exact same native projected segment multiset as the corresponding full
level output**, and both partial artifacts visibly carry the scope stamp.
3 selected and 5 full model mesh envelope spot checks passed. This verifies
a bounded deterministic subset and reduced work, not human ROI, CAD print
fidelity, physical geometry correctness or readiness for construction.
See exact aggregate `scripts/benchmark_results/selected_space_draft.json`.

No network access or additional raw source persistence. Existing dedicated worker bounds
96 MiB source, 48 MiB package, 3 GiB virtual memory, 75 s CPU/90 s wall,
same kernel gate, element/triangle/segment limits. Worklist bounds also
apply: 2,000 spaces, 20,000 unresolved edges and 2 MiB serialized JSON.
