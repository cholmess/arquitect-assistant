# Prior selected occurrence candidate worklist (local experimental)

Repeat selection can reuse identity **candidates**, not previous decisions.
`app.core.large_selected_ifc_selection_transfer.transfer(prior_inventory_raw,
prior_declaration_raw, current_inventory_raw, request_raw)` takes four bytes objects.
No original IFC is opened, no worker is called, no geometry is extracted. The exact
current inventory should be generated through the existing authorized local inventory operation.
Both inventory records are canonical and self-digest checked; raw byte identities are
independently recomputed. A coherent fabricated inventory is still not authentic source evidence.
Originals must be independently replayed by the actual fresh selected-native preparation.

Request schema `large-selected-ifc-selection-transfer-request/v1` has:
- `prior_inventory`, `prior_declaration`, `current_inventory`: exact
  `{"bytes": integer, "sha256": lowercase SHA256}` of each supplied raw record.
- `current_storey`: operator-chosen exact current `{"step_id": integer, "guid": IFC GUID}`.
- `confirm_candidate_review_only: true`.

The result is `large-selected-ifc-selection-transfer-worklist/v2`, a worklist of the
prior selected occurrences; matching GUID/class and authored storey/terminal ancestry
and membership (including space and aggregation path) can yield a current candidate.
Source-local STEP changes are supported; changed ancestry, unresolved, missing,
duplicate GUID, changed class and other storey abstain. Containment relationship GUID
change is explicitly reported for review, not silently interpreted as equivalent.
No occurrence from outside the prior selection is automatically added. A missing GUID
does not imply deletion. Each candidate requires individual current confirmation.
There is intentionally no action producing a new declaration, role, frame, cut,
band, palette, scale, template, project, geometry or approval; those require a fresh
explicit selection/plan. The original coordinates and frame are not checked here.

Existing per-record bounds: 2MiB per inventory, 512KiB prior declaration, 4KiB request,
3500 prior selections, 10000 inventory occurrences; 4MiB result. This is a metadata
worklist helper, not a portal or a source authorization mechanism.

Synthetic actual source inventory tests cover STEP renumbering with retained GUIDs,
class reassignment, missing and duplicate GUIDs, moved direct/space containment and
100 selected occurrences. The 100-row result is an operation-scale witness only,
not observed operator savings or a real revision comparison.


## V2 bounded authored-ancestry abstention

Request v1 and prior input formats are unchanged. The v2 worklist adds the
required top-level `storey_ancestry_abstention` field; it is null except when
the chosen storey has the same exact GUID but its supplied ordered terminal
aggregation chain differs semantically. In that case no rows are eligible,
as before. The witness is written once, not repeated per occurrence:

- `schema: large-selected-ifc-authored-storey-ancestry-abstention/v1`
- `comparison: ordered_hops_from_storey_no_equivalence`
- `prior_chain` and `current_chain`: exact supplied validated hops in order
  (max 31 per chain); each child, aggregation_relationship and parent includes
  STEP, GUID and IFC class only. No project/level names or original bytes.
- `differences`: zero-based `hop_index` and ordered `categories`, comparing
  GUID and IFC class, not source-local STEP. Categories:
  child_guid_changed, child_class_changed, aggregation_relationship_guid_changed,
  parent_guid_changed, parent_class_changed. An index outside one chain instead
  uses prior_hop_not_observed_at_current_index or
  current_hop_not_observed_at_prior_index. This is an ordered record comparison,
  not semantic pairing or proof an ancestor was created/deleted.

Chosen terminal ancestry must have unique visible GUIDs in both supplied
inventories; contradictions or ambiguous nodes refuse the report. The witness
is part of the v2 report digest and independently recomputed from exact
supplied inputs by portal transport and browser verification. Old v1 response
is not accepted in the current portal. Original IFC sources are still not reread.
