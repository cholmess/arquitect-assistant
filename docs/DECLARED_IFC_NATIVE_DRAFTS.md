# Native drafts from one IFC with explicitly declared source views

This optional local typed workflow extends [declared source-view
evidence](DECLARED_IFC_SOURCE_VIEWS.md). It does not reinterpret the existing
one-source-per-discipline compiler or its historical native reissue. A new
archive has schema `declared-ifc-native-draft/v1` and distinct paths;
legacy native reissue must reject it. No route, default activation, source
rewrite or invented source aliases.

## Operator inputs

1. Inventory the single unchanged IFC using the existing
   `scripts/declared_ifc_views.py inventory` command.
2. Write the explicit source-view declaration using the observed exact
   storey GUID/STEP, selected occurrence GUID/STEP/class, SI cut planes and
   bands, frame reference, and distinct view IDs. For equipment use
   `projection` with the upper band equal to the declared reference plane.
   No level name, discipline or class inference; a selected occurrence
   can be omitted by the actual geometry worker.
3. Inspect and explicitly review the native template as in
   [drawing order composer](DRAWING_ORDER_COMPOSER.md) and
   [combined stationery](COMBINED_NATIVE_STATIONERY.md). The mixed recipe
   consumes the **native template preview** confirmation hash, not that
   composer's outer composition hash. A sample-sheet stationery selection
   is only a template review, not authority to generate a particular view.
   Use a single original IFC if using the composer for the sample; do not
   run its legacy source-per-discipline drawing generation for mixed
   scopes. The mixed plan below checks every output sheet independently.
4. Explicitly declare the new native recipe. Each source view gets one
   primary sheet. `palette_role` uses the existing CAD/PDF palette only,
   not an engineering discipline: an equipment view may explicitly use
   `otra` for its differentiated layer colors. Roles are unique so source
   occurrence membership across views remains distinct in artifact layers.
   Context views must be separately declared, explicitly listed, and
   share the exact source storey and reference plane. No inherited context,
   no inferred system or equipment symbol.

Example recipe skeleton (placeholders are not executable):

```json
{
  "schema":"declared-ifc-native-recipe/v1",
  "recipe_id":"MIXED-DRAFT",
  "source":{"name":"mixed.ifc","bytes":123,"sha256":"<original IFC SHA>"},
  "inventory_raw":{"bytes":123,"sha256":"<raw inventory SHA>"},
  "declaration_raw":{"bytes":123,"sha256":"<raw view declaration SHA>"},
  "native_template":{"name":"office.dxf","bytes":123,"sha256":"<original template SHA>"},
  "paper":"A3","scale":50,
  "native_titleblock":{
    "schema":"ifc-office-template/v1",
    "request":"<exact reviewed native titleblock request object>",
    "confirmation_sha256":"<native template preview confirmation>",
    "placement":"<explicit placement object for ordinary or combined template>"
  },
  "sheet_profile":{
    "schema":"office-sheet-profile/v1",
    "project_code":"P01","project_title":"Declared project","office":"Office",
    "purpose":"Documentary review",
    "sheets":[
      {"level":"Ground","discipline":"arquitectura","sheet_id":"A01",
       "title":"Architecture section","revision":"R0","date":"2026-12-29","prepared_by":"Operator"},
      {"level":"Ground","discipline":"otra","sheet_id":"E01",
       "title":"Equipment projection","revision":"R0","date":"2026-12-29","prepared_by":"Operator"}
    ]
  },
  "view_bindings":[
    {"view_id":"ARCH","palette_role":"arquitectura","sheet_id":"A01","context_view_ids":[]},
    {"view_id":"EQUIP","palette_role":"otra","sheet_id":"E01","context_view_ids":["ARCH"]}
  ]
}
```

The sample native request explicitly binds source SHA, handles, field
roles and sample values (and, for combined stationery, the complete
selected/excluded paper partition plus declared paper). The native
template preview hash is rechecked from the actual template; all output
sheet values and layout are independently prepared using the existing
office functions. The mixed recipe and complete view/geometry plan have
their own later confirmation. Neither is proof of identity or a signature.

## Exact plan, execution, independent verify

```sh
python scripts/declared_ifc_native.py plan mixed.ifc \
  --inventory inventory.json --declaration views.json --template office.dxf \
  --recipe recipe.json --output plan.json

# Review full exact plan including every selected, omitted and excluded scope,
# source-bound request/result hashes, palette/context, extent, titleblock,
# model signatures and blockers, before supplying the plan confirmation.
python scripts/declared_ifc_native.py execute mixed.ifc \
  --inventory inventory.json --declaration views.json --template office.dxf \
  --recipe recipe.json --plan plan.json --confirm EXACT_PLAN_SHA --output draft.zip

python scripts/declared_ifc_native.py verify mixed.ifc \
  --inventory inventory.json --declaration views.json --template office.dxf \
  --recipe recipe.json --plan plan.json --confirm EXACT_PLAN_SHA \
  --artifact draft.zip --output receipt.json
```

Execution and verification each recreate the exact source-bound plan from
original bytes. The existing isolated ordinary IFC worker extracts all
declared geometry views together, with the independently verified complete
source membership inventory and one source/ordered view request/result
binding per worker reply. Only the selected verified occurrence geometry
for each view is retained in request-local memory. The operator-visible
evidence report hashes and counts remain the same as read-only scope
evidence; no unbound response or fake BIM source file is substituted.
One primary view with no emitted geometry blocks the entire archive even
if its context has geometry. Partial selected-view omissions remain visible
and subject to human review. Each storey's selected geometry produces a
common presentation extent for that storey's sheets, preserving the
original metre coordinates and explicitly declared paper/scale. No silent
scale change, translation, rotation or auto-alignment.

The actual DXF and PDF use the existing native sheet writers and stationery
composition, not a new CAD drawing algorithm. Each DXF line retains exact
original source SHA/GUID/STEP and class in its presentation layer.
The equipment sheet may carry the exact separately declared architecture
context in a separate palette layer. Before any archive is published, a
fixed isolated verifier checks strict contiguous ZIP framing, exact
manifest/view/sheet identities and member hashes, independent actual DXF
model geometry and source-tagged endpoint multiset, native paper inventory,
editable titleblock attributes and transform, viewport, and independent
actual PDF endpoint and stationery proof. Verification replays the same
scope plan and checks the supplied actual archive, not a self-hashed claim.
The compact receipt binds exact supplied archive SHA, individual member
hashes, original source/template, plan, context and geometry evidence.
It explicitly does not reproduce writer metadata or the intermediate raw
pre-titleblock DXF hash, prove pixels/native CAD plotting, attest authorship
or approve/submit anything. The new archive contains one manifest and one
DXF/PDF pair per view, no copied IFC/template or persisted source geometry.

Local trusted operator only: existing ordinary IFC cap ≤16 MiB / 3,500
non-opening elements / 500,000 triangles / 100,000 aggregate whole-source
view segments. Native output ≤250,000 segment occurrences across sheets
including explicitly repeated context, ≤48 MiB compressed / 120 MiB
expanded archive, order ≤512 KiB, plan ≤2 MiB, receipt ≤128 KiB, template
≤15 MiB. Existing worker isolation; additional fixed native verifier
3 GiB AS / 90 CPU seconds / 120 wall seconds / bounded reply with process
group cleanup and no inherited secrets. The parent CLI uses existing
private exclusive path guards, no symlinks/hardlinks/FIFOs/traversal, pinned
directory output, 3 GiB AS / 90 CPU seconds. Use external wall deadline as
appropriate. No cross-request persistence. This is not an OS sandbox.

## Evidence and limits

Synthetic mixed-source block and combined-stationery cases exercise actual
two native pairs, one original source, explicit equipment projection and
separately identified architecture context. Adversarial received archives
with changed STEP, extra paper text, PDF text/opaque clipping or extra
annotation, altered context scope, or swapped member are refused. Existing
legacy archive reader rejects this typed package. The independent proof
continues to distinguish geometry from design, engineering, source
authorship, whole-level coverage, approvals and release.

`scripts/benchmark_declared_ifc_native_blind.py <frozen-operator-directory>`
reproduces the fourth MIRADOR52 synthetic operator inputs for engineering
research only. It uses explicit authored occurrence IDs and previously
observed stationery handles, not the frozen acceptance oracle. It emits
aggregate evidence/hashes, does not publish raw sheets or alter inputs.
No ambiguous ENTREPISO selection is made. The separate frozen blind
operator/acceptance run must independently decide whether the actual
two-sheet delivery meets the brief. No human time/ROI evidence.

### Frozen operator-source engineering result (not blind acceptance)

On the isolated code integration tree
`bd5772292021c9d2b8e331c78f42cfc2e20f6350`, with the ordered source-view
bindings, strict combined stationery streams/layer/default/BYBLOCK guards,
strict typed first-draft verifier and typed palette disambiguation:

- Source IFC SHA `00ff014c38796a4481b325e40d81758d47d500ed5bf103995472ea55acf89e96`;
  station template SHA `93af5fff5fadcbab3ee470a4492455d0ad01a087123c372b3afd71ed578ae3f2`.
  Both exact original files remained unchanged.
- Architecture: 9 explicitly selected occurrences, 8 emitted at the
  declared section plane, 64 model segments, one slab omitted, seven
  non-opening occurrences excluded. Equipment: three explicitly selected
  occurrences emitted 12 clipped-projection segments, zero selected omitted,
  13 excluded. The equipment sheet explicitly includes the 64 architecture
  context segments, for 76 native model segments. No ENTREPISO selection.
- Two independently re-read native DXF/PDF pairs, six editable correct
  stationery attributes each, source-tagged exact model and v2 PDF
  endpoint/stationery verification; no approval, issue or signature.
- Plan 18,730 bytes, SHA
  `ad87c27bd513fb8e9e03ae57def30d003205bf1faddb8e5ee5da03d919ebfb0d`.
  Generated archive 22,112 bytes, SHA
  `446ab4bbd03c77a233c8b19d24b69c7f12c72458ebcb919ea8d75d8d8abfdeeb`.
  Receipt semantic SHA
  `9cdab71be6b7070a3174b61d33593b7d57a7de392cbe9762ab0eecf7e411e6c6`.
  Exact member hashes refer to that run, not reproducible writer timestamps.
- Wall times on this local run: 2.53 s plan (including inventory and
  stationery preview), 2.22 s execute, 2.09 s independent verify.
  This small synthetic input does not establish enterprise latency or ROI.

The source+template and acceptance oracle are not bundled or published;
the benchmark reproduces the engineering run from the separately supplied
original operator files. The separately staffed blind acceptance remains
the relevant check of the requested complete delivery.

### Optional local portal execution

Use the explicit loopback-only [local portal](LOCAL_DOCUMENTARY_WORK_ORDER_PORTAL.md)
with the existing exact recipe, inventory and view declaration JSON, one original
IFC, and exact original DXF template. The mixed-view panel is separate from an
ordinary native drawing order or documentary change closure. It does not compose
recipes, choose occurrence classes/context, or generate equipment tags. Select
all five files, prepare the read-only plan, inspect each view's selected, omitted
and excluded occurrences and context, then explicitly confirm the exact plan.
The download has the typed draft ZIP and matching coordinator receipt only;
there is no automatic attachment, submission or historical reissue compatibility.
The portal uses the same local admission and source caps (32 MiB of originals).
The browser validates raw digest and declared scope/member evidence; it is not a
CAD geometry, rendering, printing or professional review. Independent CLI
verification still takes the original five inputs, plan, confirmation and ZIP.

La validación de transporte del portal también descarta inventarios con
identidades de ocurrencia duplicadas o contradictorias, recuentos sin
triángulos pese a trazos emitidos y extents imposibles para la escala y
viewport declarados. Comprueba el tipo léxico entero de identificadores y
contadores relevantes, además de las huellas exactas. Antes de ofrecer un
resultado, además del directorio ZIP y hashes de cada miembro, verifica
las envolventes formatales simples que emiten los escritores (DXF textual
SECTION/HEADER/EOF y PDF con encabezado, xref y EOF). No es un parser CAD,
prueba de ausencia de etiquetas nativas ni replay geométrico en navegador:
el trabajador aislado sigue verificando contenido real y procedencia. La
prueba de navegador reutiliza un resultado sintético genuino y bloquea
respuestas rehasheadas con miembro nativo no válido y planes materialmente
imposibles, sin producir otra geometría ni guardar archivos en el portal.
