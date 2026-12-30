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
