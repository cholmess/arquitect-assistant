# Explicit mixed-native recipe composer (local optional operator)

This is a shorter way to prepare the existing typed
[mixed-native source-view draft](DECLARED_IFC_NATIVE_DRAFTS.md) inputs.
It neither replaces the geometry planner nor chooses engineering scope.
One original IFC and one native template, never fabricated duplicate
sources or historical reissue compatibility. No main API route, default activation,
LLM selection, source rewrite, geometry plan or generation.

## Guided local portal (optional)

Use the explicitly enabled, loopback-only [local portal](LOCAL_DOCUMENTARY_WORK_ORDER_PORTAL.md).
Open **Preparar vistas IFC mixtas · asistente de decisiones explícitas**.
Select the exact original IFC and template and explicitly choose whether to
read the authored Tag catalogue. Read the source and stationery inventory.
For flat or combined stationery, choose the observed layout and layer(s)
and read the scoped entities before filling the form. No scopes or label
choices are preselected.

- Enter project/recipe, explicit SI frame and format/scale.
- Add each view; choose the observed STEP/GUID storey and selected direct
  occurrence checkboxes, mode and plane/band; choose the palette and
  explicit context or none. Enter each sheet's identity and revision.
  The palette choices `calefaccion`, `ventilacion`, `gas` and
  `telecomunicaciones` are distinct presentation roles, not inferred IFC
  classes or engineering scopes; legacy `hvac` is unchanged. The existing
  unique palette, explicit occurrence and no-overlap rules remain in force.
  Each view has 50-row pages and an optional literal STEP/GUID/class filter.
  After reviewing a page, explicit add/remove acts only on the visible rows
  of that view, with an all-or-nothing cap of 3500. All selected identities
  can be inspected in inventory order and survive display-only filtering and
  pagination. Other views, off-page choices and their existing Tag decisions
  are not changed. Removing a selected occurrence removes its own Tag
  decision; adding an occurrence never selects a Tag, role or context. A
  stale display is refused; an actual mutation invalidates the previous
  composition review, bundle and handoff.
- If desired, select authored Tags only on their primary view and declare
  absolute anchor or emitted-bbox center offsets and a height. The form
  displays the measured literal; no inferred identifier or placement.
  Optional per-view text-height batching fills only blank height fields of
  already explicitly chosen Tags, after entering metres and reviewing the
  exact target list (positive height up to 1 m; nominal 1.5–6 mm at the
  declared scale). Existing heights, literal values, inclusion, placement
  mode and X/Y are untouched. Changing the view selection or scale clears
  the pending batch value; applying invalidates the previous composition
  review and handoff and still requires the exact plan and confirmation.
  Optional per-view common relative displacement fills only placements
  of already chosen Tags whose mode, X and Y are all blank. Enter both
  metre offsets explicitly (each −5 to 5 m) and review exact target
  identities before applying the relative-to-emitted-bbox mode. Existing
  absolute, relative and partial placements and all heights are unchanged.
  No anchor, bbox or visibility is inferred here; final coordinates and
  potential blockers are evaluated only during the exact plan. Any actual
  decision/source change clears the draft batch; applying revokes prior
  composition review and handoff, never confirms output.
- Select the observed template INSERT/static handles, editable field roles,
  paper entity decisions (including exclusions), reserved regions and
  viewport. Choose the sample sheet and confirm neutral stationery.
- Review the exact resolved candidate, source identities, context, literals
  and every native layout. Composition confirmation creates only the typed
  candidate bundle, not a geometry plan or native draft.
- Explicitly select the candidate and originals in the separate mixed-view
  panel. Prepare and review its exact source+geometry plan, then separately
  confirm draft output. Changing composer choices revokes that in-memory
  handoff; no automatic plan, source mutation, approval or submission.
  Manually replacing any file in a composed selection starts a fresh
  explicit five-file selection, rather than retaining four old composer
  files in a detached manual session. You can also explicitly reselect
  the complete current candidate from the composer.
  After a ready verified plan, explicitly download its exact source
  inventory, view declaration, and native recipe JSON files (the three
  submitted byte streams, not a regenerated copy). Together with the
  original IFC, original DXF stationery and downloaded exact plan, these
  are the six required inputs for one side of the read-only revision
  comparison. Save them before changing the current selection; changing
  the selection revokes their download controls. Downloading does not
  confirm a draft or compare revisions. For historical/current packaging
  also retain the independently verified native ZIP and receipt.
  In the same local tab only, you may explicitly prepare the current
  plan as the current comparison-side batch without a download. This
  retains the two already selected original File objects and four exact
  JSON byte records; the prior applied side remains untouched. Review
  and apply the proposed batch separately, then declare frame and view
  pairs. A changed or re-run native plan before application revokes
  the pending handoff. It does not establish a project or source
  relationship and never starts comparison, generation or approval.

The project, each view and the stationery/region/confirmation groups can
be collapsed explicitly after editing. Summaries keep the view ID,
selected occurrence/Tag/context counts and pending entry counts visible;
a filled group is still unverified. Collapsing never changes choices,
confirms anything or skips review. A missing/invalid guided value reopens
and focuses its relevant group before composition.

A portable **Reutilizar papelería exacta** profile is optional in the guided
form. Export only the observed template mapping, selected handles and reserved
paper/viewport coordinates, even before project/view choices are complete.
For a new project select its own IFC, the exact template bytes, mode and observed
layout/layers, then read the current inventory. Importing a profile shows its
exact template/catalogue and decisions; it revokes any previous composed
handoff but does not change the form until explicit Apply. Applying replaces
only stationery mapping/regions; sheet sample, frame/neutral stationery,
paper units, reserved area and font/XDATA declarations require new explicit
decisions. Project metadata, model occurrence/view/context, authored Tags,
label positions, format/scale and sheet revisions are not in the profile.
Same-byte renamed templates can match after a fresh inventory; another byte
or catalogue/scope change cannot. No browser storage or transfer between
operators; a local profile file is not a signature, permission, design,
composition or plan confirmation. The complete current candidate and separate
native plan are still required.

An advanced exact JSON editor/import and a decisions-only download remain
available. The browser independently binds reviewed catalogue bytes and
constructs the canonical candidate from the actual explicit choices,
including template fields/layouts and original Tag catalogue literals.
The browser also rejects internally contradictory inventory claims: eligible
Tag rows must match observed occurrence identity and be unique among
case-folded literal rows, Tag occurrence counts must be lexical JSON
integers, and observed storey/member/relationship STEP/GUID identities
cannot contradict one another. None of these report consistency checks
re-read actual IFC geometry or authenticate a catalogue.
It validates the confirmed bundle against that candidate and passes only
its exact typed bytes and original files to the mixed runner. It does not
parse native geometry, prove label visibility or assess technical design.
The portal uses the same single local admission and 32 MiB original source
cap. The CLI paths below remain available and are not activated by default.

## 1. One read-only inventory

```sh
python scripts/mixed_native_composer.py inventory mixed.ifc \
  --template office.dxf --output inventory-bundle.json
```

The bundle contains the existing exact source-view inventory (original
STEP/GUID/class and explicit direct-storey membership) and observed native
template catalogue. Storey labels/elevations are evidence only: two
same-named floors do not select one. Add `--include-tags` explicitly if
literal original occurrence Tag labels will be chosen; this includes the
existing bounded authored Tag catalogue, without choosing any labels.
No Tag metadata worker runs if the option is omitted.

For flat or combined stationery, explicitly select the observed paper
layout and layer(s) as in the existing template catalogue workflow:

```sh
python scripts/mixed_native_composer.py inventory mixed.ifc \
  --template office.dxf --include-tags --combined-layout PAPER \
  --combined-layer TITLE --combined-layer GUIDE --output inventory-bundle.json
```

These layer names are examples, not automatic assignments. The catalogue
lists actual observed candidate INSERTs, tags, static handles and optional
paper entity handles. Existing selected/excluded nonprinting guide and
combined-region checks still apply.

## 2. One explicit choices JSON

Choose storey and occurrence by the STEP IDs in the exact reviewed
inventory, not by a name/class heuristic. The composer fills the measured
GUID/class and original source identities instead of asking the operator
to copy their hashes, sizes and repeated fields. The declaration still
requires the exact explicit view kind, plane/band, frame, scope, context,
palette role (presentation only), sheet identity and titleblock selection.
To label an eligible authored Tag, explicitly select the occurrence STEP
in its primary view and declare placement and height; the composer copies
only the actual observed literal from its reviewed catalogue. An empty
`literal_tag_labels` list explicitly chooses no labels. No label or source
selection defaults.

Example choices skeleton (replace the observed IDs, names and handles;
this example is not itself executable):

```json
{
  "schema":"mixed-native-composer-choices/v1",
  "inventory_sha256":"<exact reviewed inventory-bundle digest>",
  "recipe_id":"MIXED-DRAFT",
  "frame_declaration":{
    "reference":"Operator declares local SI frame",
    "confirm_project_si_coordinates_no_transform":true
  },
  "paper":"A3","scale":50,
  "project":{"project_code":"P01","project_title":"Project","office":"Office","purpose":"Documentary review"},
  "views":[
    {"view_id":"AR","declared_role":"architecture-cut","storey_step_id":31,
     "mode":"section","plane_z":1.2,"band_bottom":0,"band_top":3,
     "selected_step_ids":[80,98],"palette_role":"arquitectura","context_view_ids":[],
     "sheet":{"level":"Ground","sheet_id":"A01","title":"Architecture section","revision":"R0",
              "date":"2026-12-29","prepared_by":"Operator"},"literal_tag_labels":[]},
    {"view_id":"EQ","declared_role":"equipment-projection","storey_step_id":31,
     "mode":"projection","plane_z":1.2,"band_bottom":0,"band_top":1.2,
     "selected_step_ids":[224],"palette_role":"otra","context_view_ids":["AR"],
     "sheet":{"level":"Ground","sheet_id":"E01","title":"Equipment projection","revision":"R0",
              "date":"2026-12-29","prepared_by":"Operator"},
     "literal_tag_labels":[{"step_id":224,"placement":{"mode":"bbox_center_offset","offset_m":[0.5,-0.55]},"height_m":0.12}]}
  ],
  "template_selection":{
    "name":"office.dxf","sample_sheet_id":"A01",
    "request":{
      "schema":"office-native-titleblock/v1","layout":"PAPER","insert_handle":"<observed>",
      "static_text_handles":[],
      "fields":[{"tag":"ID","role":"sheet_id"},{"tag":"REV","role":"revision"},{"tag":"SCALE","role":"scale"}],
      "confirm_blank_stationery":true,"confirm_paper_mm":true
    },
    "placement":{
      "schema":"office-sheet-placement/v1","reserved_rect_mm":[295,2,405,50],
      "viewport_rect_mm":[15,60,405,250],"confirm_reserved_area":true
    }
  }
}
```

For combined stationery use the existing exact combined request schema,
the selected/excluded direct-paper partition and explicit combined
placement strips/warning position. For flat stationery use the existing
flat schema and exact entity-handle selections. Do not supply measured
`source_sha256`, `declared_paper` or sample field `value` in the
template choices; those are derived only from the reviewed source and
explicitly selected sample-sheet values. Missing choices return their
exact field paths without candidate emission. Unknown/extra declared
scope, wrong membership, ambiguous Tag, missing template selection,
palette collisions, approval/signature text and stale source are rejected.

## 3. Review and confirm composition, then use the existing typed planner

```sh
python scripts/mixed_native_composer.py compose mixed.ifc \
  --template office.dxf --inventory inventory-bundle.json --choices choices.json \
  --output composition-review.json

# Only after reviewing every resolved source occurrence, Tag and sheet layout:
python scripts/mixed_native_composer.py compose mixed.ifc \
  --template office.dxf --inventory inventory-bundle.json --choices choices.json \
  --confirm EXACT_COMPOSITION_SHA --output candidate.json
```

Review includes the complete resolved canonical existing source-view
inventory, declaration and recipe, native template preview, every sheet
layout and exact candidate identities. The new full composition hash
binds the **raw bytes** of the inventory and choices and all resolved
candidate identities plus native preview/layouts. The exact raw compact
choices text is retained in the review/candidate bundle; the reader verifies
pure consistency between these visible choices and resolved scope, context,
labels, template sample values and layouts before passing the typed bytes.
The review also retains `inventory_context`, the exact inventoried object
minus the source inventory already held once in the candidate. The reader
reconstructs and verifies the complete canonical reviewed inventory bytes,
then checks resolved literal Tags against its precise reviewed catalogue
and selected template handles/fields against the reviewed catalogue and
preview. A coherent reseal that changes the candidate Tag or preview field
but retains the original choices/catalogue is rejected. Altering all
declarations and resealing them is not distinguishable from a new declaration
without original source replay; none of these self-digests authenticate an
operator or provide professional authority.
The original native
template preview hash is separately identified and cannot confirm the
whole composition. Any changed selection, context, another sheet revision,
label placement, source, template, or even raw JSON formatting requires a
new review. No geometry is extracted by the composer, so label footprints,
bbox offsets, out-of-viewport fit, emitted geometry or drawing omissions
are **not** verified at composition time.

The final private candidate bundle contains the same three canonical typed
artifacts that the previous local CLI accepted separately. The existing
CLI now also accepts the bundle as a convenience:

```sh
python scripts/declared_ifc_native.py plan mixed.ifc \
  --template office.dxf --bundle candidate.json --output plan.json

# Inspect and confirm the distinct exact SOURCE+GEOMETRY plan.
python scripts/declared_ifc_native.py execute mixed.ifc \
  --template office.dxf --bundle candidate.json --plan plan.json \
  --confirm EXACT_SOURCE_PLAN_SHA --output draft.zip

python scripts/declared_ifc_native.py verify mixed.ifc \
  --template office.dxf --bundle candidate.json --plan plan.json \
  --confirm EXACT_SOURCE_PLAN_SHA --artifact draft.zip --output receipt.json
```

The old `--inventory --declaration --recipe` input mode remains available
unchanged; it cannot be combined with `--bundle`. Bundle integrity hashes
are **not authenticity or proof of human consent**. The typed source
planner always replays the actual original IFC, template, source inventory,
explicit geometry and optional exact authored Tag evidence before requiring
its separate exact plan confirmation. The composer has no path to execute
the planner, approval, derivative writer or issuance on the user's behalf.

## Limits and evidence

Local trusted operator only. Existing source/template/metadata worker
caps remain unchanged. Combined inventory/candidate/review JSON is limited
to 8 MiB, explicit choices to 512 KiB, embedded typed artifacts to their
ordinary existing caps. Reads use existing bounded regular-file/no-link
guards; outputs private 0600 exclusive through pinned directory descriptor.
No persisted source or geometry. Use the existing typed plan/execute/verify
resource limits; this is not an OS sandbox.

Synthetic unlabelled block and labelled combined template workflows
verify that the candidate bundle recovers the previous manually declared
canonical three typed input byte sequences exactly. Real separate CLI
composition/plan/execute/verify checks use the actual existing native
artifact verifier. Stale/forged inventory and wrong explicit scope,
composition confirmation and raw choice edits, candidate corruption and
private output guards are tested. The operator now authors one choices
document instead of independently writing/cross-binding the source view
declaration, template sample choices/field values and mixed recipe; this
removes redundant transcription, not engineering decisions. The compact
bundle replaces three separate typed input arguments with one. These are
workflow/typing reductions, not measured human savings or ROI.

On the synthetic labelled combined fixture, the preceding manual typed
view declaration plus recipe use 3,676 canonical JSON bytes; the compact
explicit choices use 2,145 bytes (41.6% fewer bytes). This comparison
excludes generated inventories/review/output and does not estimate human
time or remove operator scope decisions. Independent actual same-input
comparison with the previous ordinary composer preserved exact original
block inventory/review/candidate bytes (4,706/5,775/2,224) and combined
inventory/review/candidate bytes (7,917/7,597/2,643).

An additional metadata/composition-only engineering run on the unchanged
frozen synthetic MIRADOR52 operator files used the two explicitly declared
views and three explicitly selected authored equipment Tags. Compact
choices were 2,623 canonical bytes versus 5,019 bytes of the corresponding
manual typed declaration+recipe (47.7% fewer bytes). Inventory, review and
confirmation took 2.22/2.83/3.34 seconds on that small local run. The
separate explicitly invoked existing typed source planner reproduced the
prior exact labelled plan SHA
`7889b6fe9928c6875ce58e25135c42652aff012971305ca97b64c5a709200c20`.
The composer itself never called geometry; no derivative drawing was
written, no originals were modified, and no acceptance oracle or
raw artifact was published. These are engineering workflow measurements,
not independent acceptance, customer ROI, or human time savings.
The later candidate-context hardening adds review evidence, not new typed
source/declaration/recipe content; the compact operator choice format is
unchanged.
