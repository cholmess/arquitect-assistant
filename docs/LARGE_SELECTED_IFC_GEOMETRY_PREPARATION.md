# Experimental selected-occurrence preparation for larger IFCs

**Local Linux geometry evidence, not a drawing or a new portal feature.**
The ordinary 16 MiB IFC and existing 32 MiB portal aggregate limits are unchanged.
This separate experimental core reuses the 96 MiB dedicated source cap and
the existing bounded authored-membership worklist. The selected mesh iterator
receives only explicitly declared represented occurrence objects, instead of
meshing the whole source and filtering afterward. Internal geometry kernel
dependencies (including authored opening relationships) may still be evaluated;
there is no guarantee of favorable time or memory for a large valid source.

The original IFC STEP text, exact raw filename/SHA/size, independently scanned
unique lexical STEP population, explicit IFC length unit and exact authored
membership are preserved. Unique direct-storey members and exact direct
members of a space with a uniquely evidenced IFC aggregate ancestry to the
declared storey are admissible. No proximity, room guess, recursive selection,
system classification, source transformation or whole-level coverage. An
ambiguous/missing GUID, relationship, storey, placement or competing ancestry
cannot be selected on the basis of a name. All remaining nonopening elements
are accounted as unselected, with their identity and reason; opening elements
are counted separately and not selected as standalone geometry.

## Local typed core

Use the already authorized regular local source with the existing backend
environment. Do not expose this experimental core through a remote route.
For operator integration use the same local explicit file/path guards as other
work-order CLIs; this core takes byte strings, not filesystem paths.

```python
from app.core import large_selected_ifc_views as selected
import json

# Read the exact authorized original using your trusted local operator.
# Inventory is canonical JSON with exact source identity, explicit storeys,
# complete bounded occurrence population and ancestry evidence.
inventory_raw = selected.inventory(source_name, source_bytes)
inventory = json.loads(inventory_raw)
# Review the actual inventory. Supply a NEW explicit declaration (below),
# not an automatically selected class, room, name, level or system.
# plan_raw = selected.plan(source_name, source_bytes, inventory_raw, declaration_raw)
```

Exact declaration schema, with placeholders to be replaced by **observed**
IDs and explicit operator decisions (not a runnable example):

```json
{
  "schema":"large-selected-ifc-view-declaration/v1",
  "source":{"name":"actual.ifc","bytes":123,"sha256":"<exact source SHA>"},
  "inventory_sha256":"<inventory semantic digest>",
  "frame_declaration":{"reference":"<declared project SI frame>",
    "confirm_project_si_coordinates_no_transform":true},
  "view":{
    "view_id":"AR","declared_role":"selected-authored","palette_role":"arquitectura",
    "storey":{"step_id":10,"guid":"<unique authored storey GUID>"},
    "mode":"section","plane_z":1.2,"band_bottom":0,"band_top":3,
    "selected_occurrences":[
      {"step_id":17,"guid":"<unique authored occurrence GUID>","type":"IfcWall",
       "membership":"unique_direct_storey"}
    ]
  }
}
```

The other admitted membership is `unique_explicit_space_descendant` when the
inventory independently binds that occurrence to a uniquely identified
space and declared storey. It does not select the whole space. Projection
requires the explicit reference plane equal to the band top; section
requires the plane strictly inside the band, width at most 20 m. The palette
role is a presentation label only, not an inferred engineering discipline.
No context view or inferred selection. At most 3,500 explicit selected
occurrences and 10,000 nonopening elements in the source; representation-free
selected occurrences are recorded as omissions and not passed to the iterator.

The worker independently reparses the exact original and reproduces the
authored membership worklist and compact inventory before any native geometry.
It checks lexical STEP declarations against parsed entity IDs, uses explicit
SI or a single explicit conversion to SI, and retains the dedicated Linux
parent-death guard, 3 GiB AS, 75 s CPU and 90 s worker-wall cap. Existing shared
kernel admission is used. Inventory/worklist ≤2 MiB, declaration ≤512 KiB,
selected geometry reply ≤16 MiB, preparation plan ≤2 MiB, triangles ≤500,000,
segments ≤50,000. Oversize or unsupported metadata, geometry or budget
abstains; no source rewriting/splitting or cap relaxation.

Status `ready_for_selected_native_preparation` means an exact selected
endpoint ledger is available. `blocked` means no selected occurrence emitted
geometry. Selected omissions are always explicit; nonselected counts and
identities are not an assessment of their geometry. Endpoint evidence is a
set of rounded 2D cut/projected segments (existing 1e-5 m adapter), not
complete 3D object shape or visibility. `prepare(...)` additionally returns
ephemeral source-tagged selected segment data for a future bounded native
adapter. A caller must not call it a drawing, receipt or approval. The
ordinary native verifier assumes its own exact distinct source/plan/receipt
schema and caps; this feature does **not** generate or pretend to verify an
editable DXF, PDF, office stationery or native archive. That requires a
separately typed composition and actual independent artifact verifier.

## Reproducible synthetic checks

```sh
cd backend
python -m pytest -q tests/test_large_selected_ifc_views.py
```

The synthetic original includes valid neutral authored wall/fixture/other
level geometry; an independently constructed source padded with harmless
trailing whitespace exceeds the ordinary 16 MiB limit without changing
authored entities. It is a size-boundary exercise, not a dense real-model
load/capacity benchmark. The dedicated worker accepts the exact unchanged
padded bytes, emits only selected represented occurrence evidence,
preserves explicit omissions and exclusions, and can reproduce exact
preparation bytes. Separate actual source-space membership and ambiguity,
forged/resealed inventory or worker results and stale source bindings are
tested. No external data, geometry, native drawing, source rewrite or
professional performance claim.

## Separate selected native first-draft operator

The preparation ledger above can now be used by a **separate** local Linux
native first-draft recipe. It does not change the preparation plan schema or
ordinary native IFC/dedicated complete-level archive schemas. Only one exact
view and its selected occurrence segments are sent to the existing native
office writer. No automatic context, levels, source duplication, literal Tag
labels or engineering design.

The original neutral office template must itself have a uniquely bound
editable `purpose` field in addition to sheet ID, revision and scale. Its
explicitly reviewed sample value and the current sheet register purpose must
both be exactly `PARTIAL SELECTED OCCURRENCES`. A template without that
mapping, or too small for the text/viewport, is not silently changed; stop
and review a suitable original template. The field is independently re-read
in actual DXF and PDF, in addition to the existing visible draft warning.

Example exact typed recipe structure (placeholders, not runnable consent):

```json
{
  "schema":"large-selected-ifc-native-recipe/v1",
  "recipe_id":"SELECTED-DRAFT",
  "source":{"name":"actual.ifc","bytes":123,"sha256":"<original exact SHA>"},
  "inventory_raw":{"bytes":123,"sha256":"<raw inventory SHA>"},
  "declaration_raw":{"bytes":123,"sha256":"<raw view declaration SHA>"},
  "native_template":{"name":"office.dxf","bytes":123,"sha256":"<original DXF SHA>"},
  "paper":"A3","scale":100,
  "view_id":"AR",
  "native_titleblock":{
    "schema":"ifc-office-template/v1",
    "request":"<complete exact reviewed template request with purpose binding and PARTIAL SELECTED OCCURRENCES value>",
    "confirmation_sha256":"<exact review of original template and sample>",
    "placement":"<explicit reserved area, viewport and other paper decisions>"
  },
  "sheet_profile":{
    "schema":"office-sheet-profile/v1",
    "project_code":"P01","project_title":"Declared project","office":"Declared office",
    "purpose":"PARTIAL SELECTED OCCURRENCES",
    "sheets":[{"level":"Selected floor","discipline":"arquitectura","sheet_id":"A01",
       "title":"Selected occurrences","revision":"R0","date":"2026-12-30","prepared_by":"Operator"}]
  }
}
```

Use the exact single view ID and declared palette role. Prepare the original
stationery request, exact template sample review and placement as in the
[typed single-IFC native workflow](DECLARED_IFC_NATIVE_DRAFTS.md); neither
template review nor sample metadata is approval. The new native preparation
plan contains the complete exact selected/omitted/excluded ledger, original
source identity, raw inventory/declaration/recipe/template identities,
per-occurrence endpoint hashes, paper, scale, sheet metadata, exact
template/layout evidence and model signatures.

Local Linux CLI, no network, with explicit authorization for **only the
named files**, new private outputs and an external wall guard for each
operation. The operator must review the actual raw JSON and exact sources,
not blindly copy a confirmation from a different plan:

```sh
# Inventory this exact original; then author the explicit declaration and
# recipe from observed identities and a reviewed original stationery.
timeout -k 2s 240s python scripts/large_selected_ifc_native.py inventory actual.ifc \
  --authorize-original-read --output inventory.json

timeout -k 2s 240s python scripts/large_selected_ifc_native.py plan actual.ifc \
  --authorize-original-read --inventory inventory.json --declaration declaration.json \
  --template office.dxf --recipe recipe.json --output plan.json

# Review all selected and omitted rows, the explicit scope, sheet and viewport.
# Only then provide this plan's exact confirmation_sha256.
timeout -k 2s 240s python scripts/large_selected_ifc_native.py execute actual.ifc \
  --authorize-original-read --inventory inventory.json --declaration declaration.json \
  --template office.dxf --recipe recipe.json --plan plan.json --confirm EXACT_PLAN_SHA \
  --output draft.zip

timeout -k 2s 240s python scripts/large_selected_ifc_native.py verify actual.ifc \
  --authorize-original-read --inventory inventory.json --declaration declaration.json \
  --template office.dxf --recipe recipe.json --plan plan.json --confirm EXACT_PLAN_SHA \
  --artifact draft.zip --output receipt.json
```

The local CLI preflights all named regular single-link file sizes and
aggregate ≤166 MiB before reading, pins original directory/file identities
and rechecks them after capture; no symlinks/FIFOs/hardlinks, source writing,
existing output overwrite or path traversal. The prior exact file limits
(96 MiB IFC, 2 MiB inventory and native plan, 512 KiB declaration and recipe,
15 MiB template, 48 MiB archive) remain in force. Outputs use private
exclusive atomic publication. Forced kill may leave private staging
`.drawing-order-*` only, not a valid final output. No capacity guarantee.

Both execution and independent verify re-reproduce the source preparation
against original IFC bytes and require raw native plan equality. Execution
returns a three-member ZIP only after a separate bounded actual artifact
worker validates exact ZIP framing/member hashes, native editable model
geometry and STEP/GUID/class/source SHA/endpoint multiset, reviewed
titleblock and attributes, paper/viewport, and actual PDF vector endpoints
and strict stationery/text streams. The model tags and sheet purpose remain
partial, not an assertion of whole-level geometry or room/system coverage.
The receipt binds exact archive, raw plan, selected preparation proof and
original input identities. Only the source coordinator (not the independent
artifact worker) asserts that it replayed the original source plan.
The verifier does not reproduce raw DXF writer bytes, pixels, CAD plotting,
source authorship or professional approval. A coherently changed selected
ledger, geometry, titleblock, PDF or receipt cannot stand in for the
confirmed original. A standalone received archive is not an ordinary
reissue input; verification requires all exact originals and plan.

Actual synthetic oversized input test:
```sh
cd backend
python -m pytest -q tests/test_large_selected_ifc_views.py tests/test_large_selected_ifc_native.py
```
A neutral 17 MiB padded authored exercise produces one DXF/PDF pair with
8 source-tagged wall lines, one explicitly selected cut omission and two
excluded occurrences; the unchanged original is replayed independently.
The exact template's partial purpose is visible in both artifacts. This
is proof of the bounded workflow and a source-size boundary, **not** real
dense-model performance, construction, permitting, office acceptance or
ROI. Real licensed sources require their own explicit source/selection/
stationery decisions and resource checks; do not retry with changed scopes
or caps just to obtain a drawing.

## Recibir un borrador nativo parcial en un expediente

Después de preparar y verificar un borrador nativo seleccionado mediante la
herramienta local dedicada `scripts/large_selected_ifc_native.py`, conserva
el JSON canónico exacto del recibo
`large-selected-ifc-native-receipt/v1` junto con el ZIP, plan, prueba
geométrica, selección y originales autorizados. En el requisito y revisión
correctos del proyecto, elige **Inspeccionar recibo JSON** y luego decide
explícitamente **Adjuntar como recibido**. El flujo usa el alcance actual y
guardado condicionado del expediente; no importa planos, no cambia
aplicabilidad ni registra revisión/aprobación/presentación.

La inspección de este formato es distinta de los recibos IFC ordinarios o
mixtos: una lámina **parcial** declarada, dos artefactos y trazos seleccionados
declarados. El recibo incluye las huellas de selección, prueba geométrica,
plan y ZIP, pero no el detalle de ocurrencias incluidas, omitidas o fuera de
alcance. Consulta la evidencia original para esas cifras y contrasta el
borrador nativo con el requisito: no es cobertura de planta o sistema
completo ni entrada de reemisión histórica. Aquí se valida sólo el JSON
canónico y su estructura; no se releen los originales o los artefactos ni se
verifica la correspondencia real con el proyecto o la revisión. El expediente
conserva exclusivamente los metadatos de evidencia recibida y SHA del archivo.

## Read-only two-plan selected revision register

This is **not** drawing reissue, archive comparison, or an assessment of all
geometry. The separate pure core
`large_selected_ifc_native_revision.compare(prior, current, pairing_raw)`
returns bounded canonical report bytes only. Each side is a dictionary with
exact six original byte inputs `source`, `inventory`, `declaration`,
`template`, `recipe`, `plan`, plus original `source_name` and
`template_name`. Use authorized regular local sources and existing operator
path/FD guards to capture input bytes; the core itself takes no paths and
writes no files. The 240 MiB aggregate cap does not relax any individual
existing IFC, inventory, declaration, template, recipe or plan limit.
Independent selected-native plan replays run sequentially; no native drawing
writer, archive verifier, reissue or automatic publication is invoked.

The pairing is a new explicit JSON declaration, not inferred from matching
sheet codes, levels, GUIDs, filename or project names:

```json
{
  "schema":"large-selected-ifc-native-plan-pair/v1",
  "prior_plan":{"bytes":123,"sha256":"<raw prior exact plan SHA>"},
  "current_plan":{"bytes":456,"sha256":"<raw current exact plan SHA>"},
  "prior_view_id":"AR","current_view_id":"AR",
  "common_frame_reference":"<same explicit frame reference from both exact declarations>",
  "confirm_same_project_frame_no_transform":true
}
```

Both plans must reproduce byte for byte against their original selected IFC
and office inputs; the plan semantic confirmation hash is used only as a
reproduction witness, not a claim of execution permission. An exact blocked
native plan may replay, but the register then abstains from selected endpoint
comparison. Two independently isolated metadata-only source placement
witnesses (96 MiB source cap, 45 s CPU, 50 s wall, 3 GiB AS, 128 KiB reply,
shared kernel admission) check lexical STEP population, source hash, explicit
unit, exact unique selected storey GUID/STEP and its composed local placement.
No mesh evaluation in that witness; if missing, nonupright, contradictory or
unverified, abstain.

For comparable scope the declared common frame text, same storey GUID,
observed SI origin and upright XY rotation (±180° equivalent), IFC schema,
unit semantic evidence (ignore only documented local STEP references),
declared/palette roles, section/projection mode, plane and band must agree.
STEP IDs remain source-local. This is a limited scope guard, **not**
georegistration/authenticated frame or independent alignment. Even identical
storey observations do not warrant automatic comparison of two sources for
which the operator has not declared the same frame.

Selected row outcomes:
- Same globally unique GUID and class in comparable authored membership,
  both emitted: compare only exact existing endpoint multiset digest and
  multiplicity, producing `same_observed_selected_endpoints` or
  `changed_observed_selected_endpoints`. For space descendants, exact
  authored space and aggregation GUID/class path (ignoring source-local
  STEP IDs) must remain the same; direct/space scope or class change
  abstains at that row. Containment relationship GUID changes are separately
  reported for otherwise comparable membership.
- Both selected but omitted on either side: record omission reason and
  transition, never compare endpoints or claim unchanged geometry. A
  single-side selection reports observed other-side inventory class,
  ambiguity or absence, never creation/deletion. Changed class or membership
  status also never claims geometry change.
- Whole scope abstains if frame, role, plane, band, unit, storey or orientation
  differs or cannot be verified, even if known world endpoints happened to
  be identical.

The report separately records original/plan hashes, exact replay status,
scope/witness evidence, both selected preparation counts, selected row status
counts and actual endpoint comparison count, unselected population/reason
counts and exact unselected-ledger digest, and presentation/metadata
differences. Unselected geometry is **never** compared. Same selected
endpoint sets do not prove unchanged object geometry, model, PDF/DXF,
safety, design or approval. Report maximum 8 MiB. No automatic real source
pairing or capacity claim.

Reproducible synthetic boundary and negative validation:
```sh
cd backend
python -m pytest -q tests/test_large_selected_ifc_native_revision.py
```
Two original authored synthetic revisions padded with harmless trailing
whitespace exceed the ordinary 16 MiB source limit. Their explicit selected
wall/fixture scope includes a moved occurrence, an unchanged occurrence,
an omission-to-emission transition and a representation-free selected
omission. Another authored occurrence is moved outside the selected scope
and is not compared. Independent tests use actual sources with changed
storey orientation even while preserving world endpoints, changed frame,
typed role, authored membership, class, selection and original source
identity. No real source pair is automatically matched or inferred from the
experimental larger-model geometry evidence.

### Explicit local comparison CLI

For a trusted local Linux operator, the read-only comparator also has a
separate report-only command. All thirteen inputs are explicit file paths,
never paths taken from JSON. The operator must explicitly authorize reading
them; prior/current source, inventory, declaration, template, recipe and
plan must be separate regular single-link files, even when a common
stationery or other input has identical bytes in both directories. Use
separate exact-byte copies rather than hardlinks or aliases. No source IFC
is edited or split.

```sh
timeout -k 2s 300s python scripts/large_selected_ifc_native_revision.py \
  --authorize-original-read \
  --prior-source anterior/actual.ifc --prior-inventory anterior/inventory.json \
  --prior-declaration anterior/declaration.json --prior-template anterior/office.dxf \
  --prior-recipe anterior/recipe.json --prior-plan anterior/plan.json \
  --current-source vigente/actual.ifc --current-inventory vigente/inventory.json \
  --current-declaration vigente/declaration.json --current-template vigente/office.dxf \
  --current-recipe vigente/recipe.json --current-plan vigente/plan.json \
  --pairing pares.json --output registro-seleccion.json
```

The command preflights all exact individual limits and 240 MiB aggregate
file sizes before any original byte read; it pins directories, refuses
duplicate paths/inodes, symlinks, hardlinks, FIFOs and sparse oversized
files, validates the opened file against its preflight identity before
reading, then rechecks every original path and directory. All plan and pair
identities are revalidated from captured bytes. Only the new private report
file is atomically published, exclusively (no overwrite). It does not
produce or reissue any native artifacts. A forced outer timeout during
publication may leave a private staging `.drawing-order-*` entry, not a
valid final report; use the status and exact output filename to assess the
operation. The process-level CPU/AS limits and worker caps remain in force.
The outer timeout is additional wall protection, not a capacity guarantee.

Actual synthetic CLI, path/FD and permission/stale-input regression:
```sh
cd backend
python -m pytest -q tests/test_large_selected_ifc_native_revision_cli.py
```
