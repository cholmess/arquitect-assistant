# Native drafts from one IFC with explicitly declared source views

This optional local typed workflow extends [declared source-view
evidence](DECLARED_IFC_SOURCE_VIEWS.md). It does not reinterpret the existing
one-source-per-discipline compiler or its historical native reissue. A new
archive has schema `declared-ifc-native-draft/v1` and distinct paths;
legacy native reissue must reject it. No route, default activation, source
rewrite or invented source aliases.

**Start with an original synthetic exercise:** [mixed-native training generator and walkthrough](MIXED_NATIVE_TRAINING.md) creates separate unconfirmed inputs, without source/customer files or prepared draft/receipt.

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
recipes or choose occurrence classes/context. Labels are only available with an explicit labelled recipe. Select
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

## Optional literal authored occurrence Tag labels

The normal unlabelled recipe above remains unchanged. To label only exact
existing IFC occurrence `Tag` values, use the optional local metadata command:

```sh
python scripts/declared_ifc_native.py tags mixed.ifc --output tag-catalog.json
```

The bounded existing authored-element metadata worker independently reads
the same original source and its exact global occurrence Tag index. The
catalogue includes original GUID/STEP/class, exact parsed literal `Tag`,
SHA of the literal UTF-8 bytes and uniqueness outcome. Original raw IFC
SHA binds the source including STEP string encoding. Nothing is trimmed,
case-converted, reconstructed from names/labels or inferred from type.
Missing/unsupported/ambiguous Tags are not eligible. Exact duplicates
across IFC product occurrences and casefold duplicates among the observed
authored literal candidates are refused; only simple ASCII literals
(letters, digits, dot, underscore or hyphen, alphanumeric first character,
1–40 characters) are supported.

Add an explicit optional field to the recipe:

```json
{
  "literal_tag_labels":{
    "schema":"declared-ifc-literal-tag-labels/v1",
    "tag_catalog_sha256":"<reviewed exact catalogue digest>",
    "labels":[{
      "view_id":"EQUIP",
      "occurrence":{"step_id":224,"guid":"<exact occurrence GUID>","type":"IfcSanitaryTerminal"},
      "tag":"<literal existing authored Tag>",
      "placement":{"mode":"bbox_center_offset","offset_m":[0.5,-0.55]},
      "height_m":0.12
    }]
  }
}
```

No defaults: the operator chooses each primary view, actual emitted
occurrence, literal value, and placement. Instead of a declared offset from
the exact emitted XY bounding-box midpoint, one may choose
`"placement":{"mode":"absolute_xy","anchor_m":[x,y]}`. Coordinates are
original model metres, not estimated equipment centres or inferred
annotation positions. An explicitly bounded local offset/anchor (within
5 m per axis of the emitted occurrence midpoint), and text height
that yields 1.5–6 mm of nominal paper text size, are required. A missing
or omitted occurrence cannot produce a label. A conservative text footprint
must fit entirely in the declared viewport and must not intersect/touch
another selected label footprint on that sheet. This is **not** a guarantee
against overlap with model lines, other drawing objects, pixel visibility
under arbitrary CAD settings, or print quality. The existing titleblock
and paper regions remain outside the viewport.

The labelled variant has separate plan/archive/receipt schemas
`declared-ifc-native-literal-tags-plan/v1`,
`declared-ifc-native-literal-tags-draft/v1`, and
`declared-ifc-native-literal-tags-receipt/v1`; it is not a legacy reissue
format or an unlabelled receipt. Omitting the field preserves the existing
unlabelled contract and behavior. Up to 100 explicit labels total; the
existing authored Tag metadata worker cap of 3,000 candidate occurrences
also applies and has not been increased. The source/geometry caps are unchanged. Plan and confirmation bind exact raw
recipe, independently replayed Tag catalogue and exact label values,
identity, offsets, resolved anchors and heights.

The native DXF uses neutral `IFC_AUTHORED_TAGS` editable model-space TEXT
entities with exact original source SHA/GUID/STEP XDATA and literal Tag.
Selected geometry LINE entities and source-tagged endpoint signatures
remain unchanged. The verifier checks exact text, source identity, native
placement, layer/appearance and height, with no unselected or extra labels.
PDF labels use explicit Helvetica text at the corresponding native model
baseline; the strict independently generated stationery/label raw stream
oracle admits only the exact expected suffix and plain page resources,
with actual visible text trace at its declared origin and inside viewport.
Existing independent native vector/viewport/paper/titleblock proof stays
required. This does not authenticate authorship or establish engineering,
approval, issue, full source coverage, or CAD print equivalence.

### Labelled M52 engineering reproduction

The frozen operator IFC contains globally exact unique authored occurrence
Tags EQ-L01, EQ-L02, EQ-M01 for STEP 224, 242 and 260 respectively. The
engineering benchmark has a separate explicit option:

```sh
python scripts/benchmark_declared_ifc_native_blind.py <operator-directory> --literal-tags
```

It selects those three literal occurrences for the equipment view only,
with explicit local offsets from their emitted bounding-box midpoints
(0.5, -0.55), (0.5, -0.55), (0.8, -0.55) m and height 0.12 m = nominal
2.4 mm at 1:50. These are research operator choices, not product defaults.
Actual frozen run retained 64 architecture LINE segments and 76 equipment
sheet LINE segments (12 primary + 64 explicit context), and independently
re-read exactly three additional source-linked editable native TEXT labels
on the equipment sheet and the same three literal PDF labels. Architecture
has none. Source and template untouched; no ambiguous ENTREPISO selected.
No raw source, drawing or acceptance oracle is bundled or published and
this is not an independent blind acceptance or approval.

Final guarded engineering run (integration tree
`edf8dda6a81a61c4614aafdb26e0554a7cb9d468`) independently verified the
labelled four artifacts and three visible literal tags. Plan 20,996 bytes,
SHA `7889b6fe9928c6875ce58e25135c42652aff012971305ca97b64c5a709200c20`;
archive 23,143 bytes, SHA
`cd57330ba7be9cbcc24214661ea8b28baa2277851152b9603e60f95cb576cabe`;
receipt semantic SHA
`c94ebe085319bce8d2bc8eb9422802a4822ff88c598789ebe60e3c9accc288a4`.
Wall times 3.07/3.19/2.02 s plan/execute/verify on this tiny synthetic source.
These hashes describe that run; native writer metadata can vary. The
unlabelled frozen plan retained its prior exact SHA
`ad87c27bd513fb8e9e03ae57def30d003205bf1faddb8e5ee5da03d919ebfb0d`.
An independent local comparison of the previous and labelled-capable
coordinators re-reading the same actual unlabelled synthetic archive
produced identical 3,780-byte unlabelled receipts. No measured human savings.

#### Explicit labelled variant in the local portal

The same five-file selection admits the optional exact recipe
`literal_tag_labels` declaration only when present. There is no label default
and the ordinary unlabelled typed v1 plan, archive and receipt remain distinct.
Review each selected primary view Tag, occurrence STEP identity, declared
absolute anchor or emitted-bbox center offset, resolved anchor and height
before confirming. Counts of labels are separate from geometry segment
counts. The server recomputes the authored Tag catalogue from the exact IFC;
the browser validates the literal declaration, resolved placement, exact
scope and typed receipt/ZIP bytes. The labelled-only browser transport check
also reads the generated textual DXF ENTITIES group pairs to match literal
modelspace TEXT inventory, source SHA/GUID/STEP XDATA, anchor and height to
the confirmed rows. This is not a general CAD parser, independent original
IFC Tag/geometry reread, or PDF content/visibility verification. It cannot
establish drawing semantics, infer equipment identity, or prove that labels are
appropriate for a professional drawing. Exact independent CLI verification
remains available and the labelled output is not a historical reissue package.

## Alternative after a disjoint ordinary overlay is blocked

An ordinary multi-source plan can refuse the combined package with
`empty_or_disjoint_extent_no_overlay` even when both source geometries are
legitimate: sparse authored architecture and specialty geometry may have
disjoint XY bounding rectangles. Do **not** change the source, declare a
false alignment, adjust the extents to obtain an overlap, or interpret this
guard as proof that the sources are misaligned.

If the office explicitly accepts a **different delivery scope**, this existing
single-IFC typed workflow can prepare each source as its own standalone draft.
It does not resolve the blocked ordinary overlay or fulfill a request for
architecture context on a specialty sheet. Use separate current source
inventories and source-local exact GUID/STEP selections, view declarations,
recipes, template reviews and plan confirmations. Each recipe has exactly one
view binding and `context_view_ids: []`. Keep the original paper, scale and
current sheet metadata; review the explicit frame and presentation
declarations for each new order. The standalone view independently centers
its own extent, so even equal scale does not establish a shared paper-space
origin. Never use the two sheets for visual alignment or coordinated clearance
without a separately verified method.

For an architecture section use its explicitly declared cut and band. For
standalone specialty projection the declared reference plane **must equal
the upper projection band**; if the ordinary plan used a lower cut, this is a
different presentation and requires an explicit new operator decision. No
automatic use of an upper plane, inferred occurrence scope or silent inherited
confirmation. Run the inventory, plan, execute and verify commands above for
each original, to separate fresh output paths. The two ZIPs and exact
received-only receipts remain independent; do not label them a combined
package. No geometry design, approval, submission, detection of
interferences, or whole-building/system coverage is established.

### Synthetic evidence

An independent fictional office exercise (Brisa) originally requested one
ordinary architecture/sanitary pair with architecture context. It remained
blocked: architecture extent `[0,0,6.5,0.2]` m and sanitary extent
`[1.5,0.5,4,0.6]` m are disjoint in Y. The previously downloaded blocked
plan was neither updated nor replaced. A separate engineering experiment on
the exact unchanged two original IFCs and original stationery (same synthetic
brief, current individual sheet IDs/revisions and declared frame reference)
used a standalone architecture section at 1.20 m and a **newly explicit**
standalone sanitary projection reference plane at 3.00 m, each band 0–3 m.
Both original sources were separately inventoried and the actual CLI
`plan → execute → verify` ran for each:

| Independent sheet | Revision | Source-tagged DXF lines / independently verified PDF endpoints | View center (m) |
| --- | --- | ---: | --- |
| B-301 architecture | V04 | 8 | [3.25, 0.1] |
| SB-302 sanitary, no context | V05 | 4 | [2.75, 0.55] |

There were two distinct three-member archives (manifest, DXF, PDF), two
separate received-only documentary-review receipts, and zero context views.
Independent DXF readers checked every line's exact original source SHA,
GUID, STEP and declared class palette, and editable sheet ID/revision/scale
fields; PDF readers checked current visible title values and the draft warning.
CLI verification independently replayed the source-bound geometry and
paper artifacts. The original sources, template and prior blocked plan
remained byte-identical. Raw synthetic office inputs and produced files are
not published here. This validates a **different, independently scoped**
delivery path, not the original blind combined brief, real-office acceptance,
technical design, coordinated drawings or labor savings.

The reproducible public regression uses different, newly generated
disjoint neutral wall/pipe solids with separate source bytes and explicit
selections, not the frozen operator's input:

```sh
PYTHONPATH=backend python -m pytest -q backend/tests/test_disjoint_standalone_native.py
```

It exercises actual CLI inventory, separate confirmed plan, generation,
verification, native source tags, current title metadata, PDF text,
nonoverlapping source extents, independent view centers and unchanged
originals. It produces no runtime changes or automatic fallback policy.
