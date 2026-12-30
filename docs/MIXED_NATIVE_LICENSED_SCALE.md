# Licensed single-IFC mixed native draft: bounded research witness

Run on exact product source `7d0aea8902f0cf7758ebb3f9d014591dbf156e4d`.
This is a selected-scope engineering witness, **not** a blind customer acceptance,
complete plan, engineering design, professional approval, visual print assurance,
office template acceptance, or ROI measurement.

## Source and admitted denominator

OpeningDesign Aalseth Residence, attribution to the entire project team,
[CC BY-SA 4.0 license/attribution](https://github.com/OpeningDesign/Aalseth_Residence/blob/b39c36248d0c167eaf014ea25ca3af12ad074e17/README.md),
[exact revision A IFC](https://github.com/OpeningDesign/Aalseth_Residence/blob/b39c36248d0c167eaf014ea25ca3af12ad074e17/Models%20%26%20CAD/BIM/3196%20Aalseth%20Lane.ifc).
Previously authorized local copy only: 16,368,508 bytes, SHA-256
`25132df2c591828ba94156e77abe3cdcce85f226324ea7fa3af2e458b973064b`.
IFC2X3, 304,245 STEP entities; 1,113 IfcElement, of which 61 openings
excluded, and 1,052 nonopening inventory entries. There are 581 direct-storey
members and **471 unresolved** entries. Six eligible unique direct-storey
identities; no membership inferred for unresolved entries. The bounded
authored Tag catalogue contains 996 rows: 989 eligible exact literal unique
Tag choices, seven ambiguous; this is not every nonopening occurrence.
Initial standalone inventory 3.78 s, Tag catalogue additional 2.38 s.
On explicitly chosen storey STEP145 there were 48 direct members, of which 44 were represented and uniquely
identified, including three wall occurrences and 17 furnishing
occurrences, each of those 20 carrying an eligible source Tag. These counts
refer to authored IFC classes, not inferred discipline, fitness or engineering.

The research declaration chooses all three wall STEP occurrences (31848,
125356,132378) as a cut and one actual furnishing STEP16826 as projection,
same storey, explicit plane z=1.260325 m, section band 0.060325–2.460325 m,
projection band 0.060325–1.260325 m and wall context on the furnishing
sheet. One literal existing authored Tag explicitly selected, offset from
the exact emitted bounding box midpoint (0,0.5 m), height 0.25 m nominal
2.5 mm at 1:100. The stationer is the original synthetic training template,
not an approved office titleblock or a source from Aalseth. No source
duplication, transformed coordinates, inferred labels, default selections,
altered original or claimed complete-level output.

## Measured result

| Stage | Wall seconds |
| --- | ---: |
| Composer inventory (source, Tag, synthetic stationery) | 7.21 |
| Explicit choice composition preview | 7.91 |
| Exact composition confirmation to typed candidate | 7.81 |
| Source-plan proof | 31.90 |
| Execute with isolated artifact verification | 37.68 |
| Separate original-source reproduction and archive re-verification | 33.69 |
| Total measured stages | 126.20 |

The geometry worker evaluated the whole original in one iterator for both
declared views (174,208 triangles; 12,529 whole-source output segments:
5,889 cut + 6,640 projection). The result is filtered on explicit
original STEP/GUID/class identities; the chosen subset does not avoid
the whole-source resource cost. All 3 chosen wall occurrences emitted
74 segment records; all 1 chosen furnishing occurrence emitted 7 records;
zero selected omissions. AR excluded 1,049 nonopening occurrences
(45 same storey not selected, 533 other direct storey, 471 unresolved);
EQ excluded 1,051 (47 same storey not selected, 533 other direct storey,
471 unresolved). Two native DXF/PDF pairs passed the independent exact
proof: AR 74 tagged segments; EQ 81 (7 selected, 74 explicitly declared
context), 155 total across sheets; one verified literal Tag, four verified
artifacts, two verified sheets. Context is not a second authored source.
The independent fresh source plan and archive verifier returned exactly
the same receipt bytes as execution.

* Plan: 17,803 B, SHA-256 `691ef5593d3d2c7bebc55529bbac62a5ca4e177af707ead6266459b9bbc633b2`.
* Archive: 24,125 B, SHA-256 `2722dbf12357702724bcf640c81fcee8385be5b38efc5768aa226667ac27ad4e`.
* Receipt: 5,316 B, SHA-256 `114cf60f65ddaf8caeb61555ded847fc5f0b6024023466e17027cd2c5508f545`.

These exact hashes characterize the observed run; synthetic native template
writer metadata may change in a fresh run. The unchanged ordinary source
limit of 16 MiB, 3,500 nonopening element inventory limit, 500,000 triangles,
100,000 aggregate segments and existing 3 GiB address-space/75 CPU-second/90 wall-second/64 MiB geometry worker
transport boundaries were not raised. Worker geometry was evaluated only
once for the initial plan, followed by two mandatory sequential exact
source replays (execute and independent verify), not discretionary retries.
No peak RSS was measured. This is one accepted local run, not a capacity
SLA or evidence that all models near the size limit will pass.

Reproduce locally with the repository's existing dependencies:
`python scripts/benchmark_real_mixed_native_aalseth.py /path/to/A.ifc`.
Script checks the exact pinned source and emits only aggregate diagnostics;
no original, Tag contents, source identifiers beyond explicit research STEP
choices, or derivative drawing artifacts are published or written. Strict
replay in this benchmark does not prove competent professional approval.
