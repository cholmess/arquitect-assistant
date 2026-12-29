# Offline comparison of two dedicated specialty draft emissions

The separate local operator path can generate a single-storey documentary
projection or section from an existing IFC. The ordinary reissue workflows
replay other package schemas, not this dedicated ZIP. This experimental
read-only comparator uses two **already generated** exact operator ZIPs:

```sh
python scripts/compare_large_specialty_drafts.py previous.zip current.zip \
  --confirm-common-project-coordinates --output comparison.json
```

Use a Linux local operator host, not the web/public API. The operator must
independently establish that both source revisions use a shared project
coordinate frame; no alignment, registration or inference is attempted. The
comparison requires exact matching declared direct or explicit-space scope,
storey GUID (not revision-local STEP), IFC schema, discipline, level alias,
displayed level, section/band, scale, paper and explicit declared units
(including exact unit conversion evidence excluding STEP references).

Each bounded ZIP is reopened with exactly its original three member names.
The manifest and artifact byte hashes are checked, including contiguous
local ZIP records, matching central/local metadata and bounded exact DEFLATE
streams (no orphan member or compressed trailing payload). Declared scope
population, source STEP/GUID cross-references and expanded containment/aggregate
chains are checked for internal consistency, not authenticated against IFC.
All native DXF modelspace
LINEs are reread: metre units, source SHA/GUID/STEP/layer XDATA identity,
segment counts, original ordered segment digest and extent must agree with
the declared manifest. The nominal generated paper setup and viewport center,
scale and direction are reread, not a CAD print test. Hidden/nonprinting or
nonplanar LINE metadata is refused. The PDF bytes are hashed but its vector geometry is
**not replayed here**; source IFCs are not reuploaded, no mesh/source
provenance is reverified and no PDF visibility or authenticity is claimed.

The JSON lists each valid unique GUID observation on both sides, its
revision-local STEP and emitted/omitted/unselected state. With compatible
exact class and emitted paths on both sides, endpoints are compared as an
exact unoriented multiset (no tolerance; order may differ, multiplicity is
retained). It reports exact projected path match or difference and counts
of path occurrences only observed on each side. In expanded scope, changed
space ancestry GUID path and changed containment/aggregate relationship GUIDs
are explicitly separate flags and counts; exact path equality does not imply
identical declared membership. Direct receipts do not declare relationship
GUIDs, so relationship change is unknown rather than assumed identical. It does not classify moved
versus deleted geometry, creation/deletion, hidden detail, network
connectivity, clash, actual construction or professional approval. Missing,
omitted and ambiguous identity remain explicit, not inferred. Direct and
expanded manifests cannot be paired. Source file names/hashes, ZIP,
manifest, segment and artifact hashes are retained distinctly.

A path match is a **candidate for human review**, not an unchanged IFC
object. The PDF title and DXF source tags reference source SHA, so the previous
sheet cannot be presented as the current source revision even if all
projected paths match. Exact prior/current artifact bytes may be preserved
as identical only when both source and manifest also match. No copy is
written, adopted or carried forward automatically; the script exclusively
creates the requested JSON and never overwrites an existing file.

The offline CLI bounds compressed/uncompressed ZIPs (48 MiB each; three
members), population (10k observed, 3,500 selected, 50k segments), native
parser process address-space (3 GiB) and CPU time (75s). No archive member is
extracted to the filesystem. This is not an OS sandbox or source
authentication; a self-consistent rehashed package may be invented. Do not
treat the comparator as proof of authoritative current deliverables.

Synthetic tests generate actual independent worker outputs for two IFC
revisions, an exact common-storey GUID, all STEP IDs renumbered, one changed
shape, one unchanged emitted shape, one GUID observed only in each revision
and off-storey/uncontained exclusions. Also test new source bytes with
identical projected paths, exact direct/expanded boundary, native rehashed
tamper, unit conversion, archive limits, conflicting scope and CLI
exclusive output. No real project reissue time or accuracy is asserted.

## Actual publicly licensed A/B revisions: Aalseth Residence
Entire OpeningDesign Aalseth Residence project team, CC BY-SA 4.0, exact
publisher README license verified independently at both [A](https://github.com/OpeningDesign/Aalseth_Residence/blob/b39c36248d0c167eaf014ea25ca3af12ad074e17/README.md)
and [B](https://github.com/OpeningDesign/Aalseth_Residence/blob/70e393fddbe19b5e1679150c99327367d3f7b48c/README.md).
Same path in each commit (`Models & CAD/BIM/3196 Aalseth Lane.ifc`), exact
previously obtained local bytes. A: 16,368,508 B,
`25132df2c591828ba94156e77abe3cdcce85f226324ea7fa3af2e458b973064b`;
B: 16,515,675 B,
`16890fd7fd4e2cbc23afebdd1b387e97d05bf189db574ceb2fb6f5c6c9d0abd3`.
No source edit, derivative outputs written or published; aggregate only.
Actual independently authored revisions, no planted change truth.

Operator explicitly selected BASEMENT GUID `0fnU52hGXBsOesFaOVJqr6`,
STEP #139 both versions; expanded explicit ancestry scope with zero
selected space descendants. Both declared foot-to-metre conversion 0.3048
(identical exact parsed conversion evidence). Independent source read
established matching complete storey placement matrix and world-coordinate
context matrices, coordinate dimension and true-north declarations; common
frame declared for this bounded test, not alignment or georeferencing proof.
Explicit projection band -2.321 to 0.061 m, section parameter -1.1m, A2
1:200 and mixed-authored-geometry `otra` label (no specialty classification).

| Measure | A | B |
|---|---:|---:|
| Selected / emitted | 157 / 116 | 205 / 161 |
| Selected omitted | 41 | 44 |
| Outside scope / missing containment | 424 / 471 | 445 / 471 |
| Independently checked DXF / PDF paths | 1,635 / 1,635 | 2,812 / 2,812 |
| Catalog / generation seconds | 3.45 / 9.57 | 2.99 / 9.07 |
| Peak sampled parent + worker RSS KiB | 881,920 | 953,852 |
| Native package bytes | 79,104 | 114,174 |

Both worker outputs independently checked exact ordered segment hash and
PDF endpoint/multiplicity map; max endpoint deviation 0.0000788 pt.
Every emitted source identity and containment/ancestry independently
checked (116+161), mesh envelopes sampled three each. A omitted one
missing representation and 40 out of band; B one missing representation
and 43 out of band. All four worker children reaped.

**Comparator:** 94 same GUID/class exact projected path matches, zero
same-GUID emitted path differences or declared membership/lineage changes.
22 emitted GUIDs only observed in A, 67 only observed in B; across the
full inventoried population 48/117 respectively only observed, 910
matched GUIDs unresolved because not emitted on both sides. Zero ambiguous
or invalid GUID records in these inventories, zero automatic cross-GUID
pairings. Separate source-only direct-selected globally unmatched scope
(22 A / 70 B, including omissions): five exact globally unique nonempty
same-class Tag candidates, no missing tags or tag collisions among those
rows. No candidate declared equivalent; no identity inference, no
classification of creation/deletion/movement. This is actual evidence of
identity churn and scope changes, not proof of accuracy at detecting
design changes. Source SHA changed, so no prior sheet carried forward.

Bounded aggregate output and reproducible command:
```sh
python scripts/benchmark_paired_specialty_aalseth.py /path/A.ifc /path/B.ifc
```
`scripts/benchmark_results/large_specialty_aalseth_pair.json`
