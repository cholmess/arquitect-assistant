# Separate explicit IFC space-descendant scope (experimental)

Direct-only `large-specialty-draft/v1` remains the default and does not
include space-contained elements. This separate protocol is specifically
motivated by an observed BSI HVAC model: all 2,114 non-storey direct spatial
targets were `IfcSpace`, 912 with exact unique aggregation ancestry to
Second Floor; the direct-only selection of 689 omits most potential
space-contained fittings/terminals for that level. This is a product
coverage gap, not permission to infer containment.

In the already separately enabled, local dedicated IFC specialty operator:
read a specific expanded catalog with `POST /specialty/storeys-with-spaces`
and `X-Confirm-Space-Ancestry: true`, or CLI
`python scripts/large_specialty_client.py model.ifc --space-catalog`.
The normal direct catalog remains `/specialty/storeys`.
The expanded catalog reports potential exact uniquely aggregated descendant
counts/classes by storey and explicit resolution/abstention reason counts.
No geometry or automatic generation follows the catalog.

For generation, use the same exact source SHA/name, unique selected storey
GUID+STEP, declared SI band/section and paper/scale, but separately opt in by:

    "schema": "large-specialty-storey-spaces-draft/v1",
    "confirm_explicit_storey_scope": true,
    "confirm_explicit_space_ancestry": true

The generation route remains `/specialty/generate`; the distinct request
schema is required. Output manifest schema
`large-specialty-space-documentary-draft/v1` cannot masquerade as a
direct-only result. The PDF/DXF header explicitly says DIRECT + EXPLICIT
SPACES, shows the actual IFC storey name or STEP and source hash prefix,
not an inferred floor or user alias replacing the actual storey.

Narrow scope: elements with an exact unique containment relation into the
selected storey, or into an exact IfcSpace whose unique explicit
IfcRelAggregates ancestry consists only of IfcSpace nodes up to that
selected IfcBuildingStorey. Exact relation/child/parent GUID and STEP
evidence per chain. No floor guess from coordinates, elevation, names,
nearest geometry, zones, references or containment into an unrelated
spatial object. Cycles, excessive depth, duplicate/multiple parents,
missing parent, unsupported parent type, invalid or ambiguous identity and
competing relationship semantics are unresolved and not included; each
unselected reason is explicit. Whole-level coverage remains false.
All aggregation/nesting edges count with existing containment edges within
the same finite 400k relationship cap; all direct+descendant selected
elements share the existing 3,500 element, 500k triangle, 50k segment,
48 MiB package, 3GiB/75 CPU/90 wall worker caps. No relaxation or partial
success if a cap exceeds. The worker emits per-element selection scope and
containment/ancestry provenance for included and selected omitted; the
manifest accounts separately for direct vs descendant selected, included
and omitted.

Independent QA is required before a licensed expanded benchmark. Existing
synthetic corpus covers immediate and nested spaces, other floor, missing
and multiple aggregation, cycle, invalid/duplicate relation and space GUID,
competing containment/nesting, resource guard and explicit opt-in; the
independent benchmark rereads every emitted original source element's
containment and ancestry plus all DXF/PDF path endpoints and sampled mesh
envelopes. This does not verify spatial physical placement, align models,
infer MEP connectivity, infer designs or prove visual/engineering
completeness. Detailed licensed results and remaining abstentions are
recorded after exact post-QA source runs. Do not market as broad
multidisciplinary generation.

## Independent QA and licensed HVAC expanded full-band result

Independent adversarial QA (before actual expanded source run) found and
closed duplicate containment relationship GUID, malformed second containment
with missing target, and cycles crossing the terminal selected storey.
Expanded mode now requires exact unique containment relationship GUID+STEP
as well as target identity, keeps malformed competing statements instead
of ignoring them, validates selected storey terminal aggregate ancestry
above the boundary (no additional elements included from parents) and
records exact terminal chain. Catalog exposes exact unique direct counts,
terminal guard outcome and containment resolution counts. Partial top-level
IFC with absent parent can terminate; no guessed parent is manufactured.
A selected storey with conflicting/cyclic/unsupported parent ancestry rejects
the expanded request completely. Direct-only mode is unchanged.

Post-QA actual same HVAC source, same exact selected storey STEP/GUID,
4.57–9.25m band, projection, A2 1:200. Catalog terminal guard
`unique_terminal_storey_boundary`. No clipping, tessellation or resource
thresholds loosened to make it pass:

| Measured | Expanded exact direct + space scope |
|--|--|
| Exact selected direct / space | 689 / 912 |
| Included direct / space | 684 / 912 |
| Selected omissions / unselected | 5 outside band / 2,103 (901 other direct targets, 1,202 other-storey spaces) |
| Triangles / segments | 228,076 / 32,052 |
| Catalog / package generation | 7.20s / 71.65s |
| Child CPU combined | 77.51s |
| Sampled peak parent / worker / simultaneous RSS | 138 / 725 / 862 MiB |
| Children unreaped | 0 / 2 sequential |
| Package size | 855,614 B |
| Exact segment SHA | `d629e60635ff06efadbf762a85971153f9524034dbb6b55729625a2a01832aa3` |
| Independent original identity/containment/ancestry | all 1,596 included elements + exact terminal-storey hops |
| Independent DXF/PDF endpoint reread | all 32,052, max deviation .000079163pt |
| Source mesh envelope spot checks | 5 actual elements across selected scope |

This demonstrates material added documentary geometry compared with the
direct-only 684 included/15,493 line draft, not independently engineered
HVAC design, complete floor coverage or production throughput. Generation
takes close to the 75 CPU-second worker ceiling (total CPU above includes
catalog separate process). Repeated or different source outputs may exceed
the unchanged cap; fail closed. No claim that all specialist models work.
Exact original/derived source documents remain local; only aggregate counts
and hashes shown. Demonstration ran through actual dedicated ASGI endpoint
with capacity check (local actual socket smoke also passed synthetic only).

Reproduce with already acquired exact 26,914,597-byte source:
`python scripts/benchmark_large_specialty_draft.py Clinic_HVAC.ifc --model hvac --full-band --with-spaces`.
A final independent budget consistency patch additionally includes the full
uncompressed ancestry manifest plus DXF/PDF in the existing 48 MiB package
cap, matching the client. That patch was applied after the measured expanded
run; no resulting fixture/source/geometry policy change, and its dedicated
synthetic cap regression passed. The measured expanded run is not falsely
described as a production capacity certification.
