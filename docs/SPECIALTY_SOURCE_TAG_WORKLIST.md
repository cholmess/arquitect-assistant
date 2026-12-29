# Source-reproduced Tag candidate worklist for documentary packages

Separate experimental Linux **read-only CLI**; no new route, capacity or
automatic mapping in the original small IFC comparison, dedicated specialty
operator or closure. The existing exact Tag candidate report alone has no
information about the projected documentary package, and the existing
specialty comparator only compares exact unique same GUID/class path
multisets. The bridge binds those existing tools without treating a Tag as
historical identity or geometrical equivalence.

```sh
python scripts/specialty_candidate_bridge.py A.ifc B.ifc A.zip B.zip candidate-report.json \
  --confirm-common-project-coordinates --output review-worklist.json
```

Generate `candidate-report.json` via existing small IFC cross-GUID candidate
workflow (products or authored-elements profile); supply both exact original
IFC source bytes again, with same original names/hash, and two previously
generated exact specialty ZIPs. Explicit common project frame remains
mandatory to compare package scopes; the bridge performs no alignment.
Small source limit 16 MiB each; report ≤8 MiB; packages existing 48 MiB each;
local CLI CPU/address-space bounds; no input or output writes except the
requested exclusive new JSON. Existing validated workers independently
re-read the source register and global Tag index, regenerate the original
source comparison and candidate report using their exact declared hashes,
then require canonical equality to the supplied candidate JSON. A rehash
alone cannot prove the source candidate.

The existing exact specialty comparator rereads package manifests and exact
DXF segment evidence, and requires equal scope/band/scale/paper/units.
Original IFC name and byte SHA must match the package source reference
on each side. A candidate enters this worklist only when BOTH distinct
GUIDs are exclusively observed in their respective full package inventories,
actually emitted under the declared scope, same source GUID/STEP/IFC class
and exact globally unique literal occurrence Tag per existing worker.
Because both exact original IFCs are provided, a separate bounded metadata-only
worker also rechecks lexical/parsed STEP population, IFC schema, exact source
unit, complete accounted element GUID/STEP/class inventory, selected storey
catalog and actually declared direct/expanded selected containment. Expanded
space and terminal-storey chains are compared with exact relationship and
ancestor GUID/STEP/class, not just STEP numbers. Contradictory package catalog,
selected scope or ancestry rejects the worklist; a valid candidate omitted from
one emitted package is excluded with reason, never promoted. This does not
recompute geometric inclusion, paths, mesh, PDF or print. The local CLI opens
regular inputs nonblocking and never overwrites existing output. No fuzzy matching, no automatic cross-GUID geometry comparison
or carry-forward. No claim that the source geometry or original PDF visual
representation was replayed by this bridge, no source authority, creation or
deletion, professional approval or whole level completeness.

## Actual licensed repeated project evidence
Same OpeningDesign Aalseth Residence A/B exact source pair and explicit
BASEMENT documentary frame as documented in LARGE_SPECIALTY_DRAFT_COMPARISON,
CC BY-SA 4.0, entire project team attribution. Both source bytes under the
small IFC 16 MiB limit, no limits raised. Regenerated both documentary
packages in memory for this experiment, existing independent source
ancestry/mesh spot/DXF/PDF oracle again checked 1,635 and 2,812 emitted
path occurrences; package comparison still has 94 exact same-GUID matches,
22 emitted previous-only and 67 emitted current-only. No source or package
published; aggregate evidence only.

Existing independent authored-element metadata candidate report contains six
exact unique Tag/class pairs across scoped source profile. Bridge reproduces
report and binds exact package scope/source:
- **5 eligible human-review candidates** (3 IfcDoor, 1 IfcWindow, 1 IfcWall),
  both emitted and source membership STEP evidence matched.
- 1 excluded because not emitted on both package sides.
- 0 automatically paired identities, 0 cross-GUID geometric comparisons.
- Reproduction + binding 6.90 seconds in one measured run, not human ROI.
  Comparison still does not adjudicate drawings or establish actual changes.

The published aggregate above measures the original bridge before the added
independent package-to-source metadata guard; the guard is separately covered
by actual synthetic source/worker regressions. Do not treat the earlier timing
as a measurement of the strengthened worker.

Reproduce aggregate actual run using the same previously authorized source
pair: `python scripts/benchmark_paired_specialty_aalseth.py A.ifc B.ifc --tag-worklist`.
Aggregate `scripts/benchmark_results/large_specialty_aalseth_tag_worklist.json`.
No raw candidate Tags or design/line geometry are published in benchmark.

### Hardened independent source membership worker: actual rerun
After additional independent QA (exact source lexical STEP, scope population,
unit and ancestry identity checks), reran the exact licensed A/B pair on
combined base `93769af`. Both original sources' metadata membership replay
passed before candidate worklist assembly. Same six original source
candidates, five eligible emitted candidates (3 doors, 1 window, 1 wall),
one excluded not emitted both, zero automatic pairs. Worklist reproduction
and binding including additional source metadata worker: 11.10s; actual
worker projection A 7.39s / B 7.16s, independently reverified 1,635/2,812
DXF/PDF lines with previous exact comparison counts. No geometry replay by
the bridge itself, no source/candidate/derivative published or retained as a
new file.
Aggregate `scripts/benchmark_results/large_specialty_aalseth_tag_worklist_hardened.json`.
