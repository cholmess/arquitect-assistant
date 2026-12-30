# Orden local de producción de planos IFC nativos (primera generación)

## Integration decision

Existing drawing tools already cover:

* Standalone explicit documentary primitive/operation contract:
  `/api/v1/plan-compiler/contract/preview` → human digest confirmation →
  `/contract/generate`; compare/regenerate for exact changed sheets. The
  separate `contract_full_reissue_operator.py` plan/assemble/verify preserves
  previous exact bytes and explicit retirements. Do not duplicate it.
* Direct native IFC reissue: `/native-reissue/inspect` (inventory only),
  `/native-reissue/preview` (exact prior ZIP + prior/current IFC + template,
  actual replay), `/native-reissue/export` (confirmed exact review hash).
  It preserves unchanged bytes and distinguishes legacy versus v2 PDF
  endpoint proof; no new reissue agent path is required.
* First direct native IFC issue: `/generate` already checks native template
  confirmation and creates the derivative, but there was no reusable
  exact source/level/geometry preflight plan for an agent to show a person
  before generation, or separate compact evidence receipt. This local
  composition fills that **specific** gap, without changing API/UI.

This is not a plan designer. It only uses explicitly selected existing IFC
geometry, source disciplines, storey identities, world cut planes, native
stationery and sheet profile. No layout engineering, code compliance,
automatic alignment, system design, issue, submission or authority claim.
It is intentionally separate from the literal-change documentary work-order
runner; its PDF/DXF output may become input to that workflow only after a
separate explicit operator selection/binding. No automatic handoff or
checklist status mutation.

### Input: explicit, source-bound order

A private local source directory contains the exact regular IFC files and
original DXF template. A separate JSON order declares (illustrative placeholders,
not an executable universal recipe):

```json
{
  "schema": "drawing-production-work-order/v1",
  "work_order_id": "CASE-DECLARED",
  "frame_declaration": {
    "reference": "Operator's explicit common project coordinate declaration",
    "confirm_common_project_coordinates": true
  },
  "sources": [{
    "identity": {"name":"architecture.ifc","bytes":123,"sha256":"<exact SHA-256>"},
    "discipline":"arquitectura",
    "level_bindings":[{"level":"N1","storey_guid":"<exact source IFC GUID>","storey_step_id":42}]
  }],
  "native_template":{"name":"office.dxf","bytes":123,"sha256":"<exact SHA-256>"},
  "compiler_manifest": {
    "levels":[{"level":"N1","section_z":1.2,"band_bottom":0,"band_top":3}],
    "scale":100,"paper":"A3","disciplines":{"architecture.ifc":"arquitectura"},
    "confirm_common_coordinates":true,"room_tags":false,
    "native_titleblock":{},"sheet_profile":{}
  }
}
```

Fill the exact existing native titleblock request/confirmation (`ifc-office-template/v1`)
and office sheet profile (`office-sheet-profile/v1`); obtain the template
preview and human-reviewed field bindings from the existing native tools.
No implied default office signature or approval. The sheet profile must
explicitly record every level × source discipline for this first-issue recipe;
no silent omission or sparse scope. Each source maps every declared level to
one unique actual source storey GUID and STEP identity. Source metadata
catalog checks unit evidence, unique storey identity, explicit placement
origin and terminal aggregate guard. This does **not** establish common frame,
level equivalence or per-element room/storey membership. The ordinary compiler
still cuts/projects all eligible source model geometry by the explicitly
declared plane/band; direct storey identity is context only. Never infer a
storey or source alignment from equal names, elevation, unit or extents.

An independent heating source may be declared as `calefaccion` and an
independent ventilation source as `ventilacion`; `hvac` retains its existing
meaning and palette (no automatic migration or merging). `gas` and
`telecomunicaciones` are likewise distinct explicitly declared generic native
drafting roles. They use the same existing extraction, unique-source-role,
frame-declaration, extent-overlap, paper and exact proof checks; no system
classification, routing/design, cross-model alignment or engineering
approval is added. The ordinary limit remains six distinct IFC files and
60 MiB aggregate (16 MiB per IFC), including architecture. A disjoint or
missing required role still blocks the ordered complete draft. These native
role names do not automatically map to PDF coordination or project-dossier
requirement categories; the operator declares those scopes separately.

### Three explicit local steps

```sh
timeout -k 2s 120s python scripts/drawing_production_work_order.py plan order.json ./sources --output drawing-plan.json
# Read the complete plan, source identities, level/frame declarations,
# actual sheets, native viewport, summary of omissions and blockers.
# Only after a person supplies the exact confirmation hash:
timeout -k 2s 120s python scripts/drawing_production_work_order.py execute order.json ./sources --plan drawing-plan.json --confirm SHA_PLAN --output drafted-sheets.zip
# Independently resupply exact inputs and the chosen artifact archive:
timeout -k 2s 120s python scripts/drawing_production_work_order.py verify order.json ./sources --plan drawing-plan.json --confirm SHA_PLAN --artifact drafted-sheets.zip --output drawing-receipt.json
```

`plan` uses existing dedicated source metadata read and native compiler preview,
no drawing artifact generation. It lists exact source and raw order hashes,
source level identity and units, declared frame reference and sheet format,
actual geometry-derived sheet signatures/line counts, native layout and
field binding, source report digests, omission counts/reasons and warnings.
An unavailable source, wrong/ambiguous level, unsupported geometry or an
absent required sheet yields a blocked plan, not a partial package.
Omissions remain visible: a plan without blockers does not prove completeness,
capacity, paper appearance or engineering correctness. The person must
review them before confirming. No raw mesh or source bytes in plan.

`execute` independently rebuilds the plan from exact inputs, checks the
literal plan bytes and confirmed hash, compiles through existing workers
(reusing only request-local geometry cache) and runs the same independent
post-generation proof before publishing any derivative. `verify` repeats
source/plan replay and inspects the supplied actual first-issue native ZIP:
strict members/contiguous local records and bounded deflate; exact raw member
hashes, source manifests, declared sheet inventory, source report digests,
canonical model/geometry signatures and worksheet metadata; actual native
DXF/titleblock/viewport plus v2 PDF vector endpoint proof through the
existing isolated CAD prior-artifact worker. First-issue-only exact SHA/GUID/
STEP/class-layer occurrence check is additionally compared for actual model
entities against replayed source provenance. First-issue verification also
checks the fixed DXF layout/blocks, draft text geometry, titleblock insertion
transform and actual entity/attribute counts, and compares actual PDF text and
outside-viewport stationery paths to an independently rendered template and
replayed room labels. Extra paper annotations, altered insertion transforms,
and unsupported PDF images/links/annotations/widgets are refused. These are
bounded semantic checks, not a pixel/plot equivalence or author authentication.
Historical reissue callers retain their existing semantics. Regeneration bytes are not promised: native writer
metadata may vary, so proof is semantic and binds the **exact supplied ZIP**
SHA and all member SHA hashes, not that a particular tool invocation created
it. The generated pre-titleblock raw DXF is not retained and its byte hash in
the received manifest is a declared generator audit field, not replayed; the
receipt explicitly marks this hash unreproduced. The actual entity and editable
attribute counts are checked independently. A different source, sheet,
template, altered/rehashed model tag, false approval field, unrecognized paper
annotation or extra/hidden member is refused. No original rewrite.

The separate compact `drawing-production-work-order-receipt/v1` carries
raw order/plan/archive IDs, exact source/template/geometry/actual artifact
bindings, v2 vector proof and received-only status. It is not a signature,
actual review, source authentication, accepted project state or professional
approval. Retain original files, order, plan, ZIP and receipt separately.
Attach receipt only as received evidence using the existing general checklist;
this prototype does not register a new typed web receipt inspector or persist
source files. No network or auto submit.

### Limits

Local trusted private directory, no network or route added. Ordinary source
limits unchanged: 1–6 IFC files, each ≤16 MiB, ≤60 MiB combined, template DXF
≤15 MiB; existing fixed geometry and CAD workers/caps. Order ≤512 KiB JSON,
plan ≤2 MiB, receipt ≤128 KiB; archive uses existing 48 MiB compressed /120 MiB
expanded native cap. CLI parent 3 GiB address space/90 CPU-s, external wall
limit as shown, workers keep their existing admission/CPU/wall limits.
Inputs regular, with exact source sizes checked before reads; no traversal
segments, symlinked path components, FIFO or hardlinks, and no duplicate inode.
Raw identities checked after capture. Output directory pinned before work; new
private 0600 staged and exclusively published via the directory descriptor,
with no overwrite even if a file appears meanwhile. Use trusted local
directories, not a filesystem adversary. Inputs never copied or mutated.
Failures do not produce final ZIP; abrupt termination may leave a private
staging file. Capacity on maximum inputs/concurrency not established.

## Actual validation

Synthetic tests exercise the direct native two-source fixture, exact plan
replay, confirmed execution, independent verified receipt, stale raw source,
template/order/plan/confirmation, unsupported source, absent/incorrect
source storey, partial/disjoint specialty rejection, wrong valid issue,
rehashed wrong STEP tag, trailing ZIP data and contradictory manifest
claims. Actual local CLI plan/execute/verify leaves source bytes unchanged,
rejects overwrite and symlink; outputs private 0600. 24/24 first-issue tests including independent room-tag multiplicity and
rehashed audit/stationery attacks, plus 8/8 prior native reissue tests,
passed. No user data or external transmission.

A sequential licensed first-issue holdout was repeated after the independent
stationery/manifest hardening, using OpeningDesign Aalseth
Residence (entire project team, **CC BY-SA 4.0**;
[license/attribution](https://github.com/OpeningDesign/Aalseth_Residence/blob/master/README.md),
[pinned source A](https://github.com/OpeningDesign/Aalseth_Residence/tree/b39c36248d0c167eaf014ea25ca3af12ad074e17)).
Exact 16,368,508-byte source within ordinary cap, SHA in aggregate; one
explicit BASEMENT GUID/STEP139, 304,245 source STEP entities, explicit
FOOT→metre 0.3048, storey origin -2.320925m, same 1:200 research section
as prior licensed native benchmark. Synthetic native stationery; no real
issued titleblock and no other source alignment. Final exact guarded rerun: plan 33.21s, execute
31.38s, separate verify 29.49s, plan 4,820B, ZIP149,019B, receipt2,644B.
These are local machine times, not human time saved or a comparative speedup.
Exactly one sheet, two native artifacts, 3,417 model line occurrences:
all v2 PDF endpoint proof at 0.002pt and exact source SHA/GUID/STEP/class-layer
occurrence counts replayed. Reported 29 elements without representation
and 902 outside/no section; no inferred completeness. No blockers for this
explicit bounded scope. No raw source or generated artifact published;
aggregate only `scripts/benchmark_results/drawing_production_work_order_licensed.json`.
Reproduce once on exact licensed input when local capacity permits:

```sh
python scripts/benchmark_drawing_production_work_order.py /path/A.ifc
```

This verifies one actual first-issue documentary subset and a small synthetic
multi-source workflow, not commercial human time savings, full project
coverage, system design, approval, physical CAD plotting or maximum scale.

### Optional neutral starter download

For an operator without office stationery, the project handoff guide offers
`/examples/neutral-stationery/edivetra-papeleria-neutra.zip` as a manual download
of [four original neutral draft-only DXFs](../examples/neutral-stationery/LEEME.md),
manifest and guide only. No order, approved profile, imported selection, plan
or drawing output. Choose the A3 block-only variant for the dedicated guided
large selected-IFC operator; combined A3/A2/A1 for the compatible ordinary or
CLI native workflow. Review the exact proposed field/region scope before
confirming anything; this is not office approval or plot certification.
The ZIP is 132,574 bytes, SHA-256
`55ba9c6b36584b968757449c4a68ce773831f94eb122c1dc20fb67fe47219e84`.
`python scripts/check_neutral_stationery_download.py` verifies the original
and public bytes; append `--check-build` to check an existing SPA build.
The selected loopback pilot smoke also checks the actual served bytes.
