# Selected-source scale exercise — aggregate results

A separate local research exercise used two authorized releases of a licensed
heating IFC model. It froze the selected scopes before requesting geometry,
using first 500 eligible unique direct authored-storey members in ascending
source-local order, then all eligible visible members of that same declared
storey. Geometry was not used to select the cohort. The previously declared
local frame, cut and projection band remained unchanged. No size, CPU,
memory or worker caps were increased; no unsuccessful attempt was retried.
Raw IFC inputs, exact source identifiers, records and output fingerprints are
kept private. Nothing identifies a customer, project or actual property here.

| Release | Selected | Emitted / outside cut-band | Lines | Preparation | Combined peak RSS |
|---|---:|---:|---:|---:|---:|
| Earlier | 500 | 458 / 42 | 17,748 | 56.77 s | 439 MiB |
| Earlier | 739 | bounded worker abstained | not available | 78.36 s | 436 MiB |
| Later | 500 | 484 / 16 | 23,152 | 30.36 s | 520 MiB |
| Later | 732 | 694 / 38 | 32,802 | 35.71 s | 525 MiB |

The earlier full selected scope returned an extraction failure from the
bounded worker. No partial output, precise failure diagnosis or successful
retry is claimed. Three of four preparation attempts succeeded.

A single further **actual native output** attempt used only the later
release's predeclared 732 selected occurrences, at a fixed A3 paper size
and 1:250 scale. It succeeded: one editable DXF and matching PDF, 32,802
source-tagged lines, 694 emitted, 38 outside the declared cut/band, 1,063
unselected occurrences not requested for geometry. Exact plan 37.10 s,
execution 62.74 s, independent re-verification 42.74 s, total 143.93 s
including orchestration; combined peak RSS 652 MiB. Both independent
receipt reproduction and re-opening the actual DXF source-tagged endpoints
for the selected occurrences succeeded, as did the independent PDF endpoint
and draft label checks. The original sources were unchanged. No native
artifact bytes from these real inputs are published or retained here.

The fixed scale is an explicit research declaration, not a recommended scale
or an assessment of readability. This does not establish whole-building,
full-discipline or complete authored-storey drawing coverage, geometry from
unselected occurrences, engineering correctness, design, site safety,
professional approval, human productivity or deployment readiness. It is
evidence that a larger explicitly selected documentary scope can succeed in
one release and legitimately abstain in another under the same limits. The
repeatable office pilot and actual professional review remain required.
