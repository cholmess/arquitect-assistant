# Independent licensed model revision verification (2026-12-29)

## Actual project: Aalseth Residence

OpeningDesign is the original architectural practice publishing project work. The [project repository and license](https://github.com/OpeningDesign/Aalseth_Residence/blob/master/README.md) explicitly cover its work under CC BY-SA 4.0 except where noted, with attribution to the whole project team. The [first pinned revision README](https://github.com/OpeningDesign/Aalseth_Residence/blob/b39c36248d0c167eaf014ea25ca3af12ad074e17/README.md) contains the same license. The [Bonsai project](https://bonsaibim.org/) independently attributes the model to OpeningDesign and project team. Use commercial/open-license terms only as stated by publisher; no model bytes or derivatives copied into this repository. We process pinned source bytes read-only in memory or temporary local benchmark files; no source bytes are committed or redistributed. The public source includes author metadata and is not included here.

Same path in three public commits, with verifiable distinct IFC header and git dates. Same IFC2X3 project GlobalId across inspected first/last revisions. These are actual independent architectural author exports, not our planted changes; publication commits do not prove formal contractual acceptance.

| Git commit (UTC) | IFC export timestamp (header, timezone unspecified) | Exact bytes | SHA-256 |
|---|---|---:|---|
| [b39c362 · 2019-11-09 00:00:51Z](https://github.com/OpeningDesign/Aalseth_Residence/commit/b39c36248d0c167eaf014ea25ca3af12ad074e17) | 2019-11-08 17:52:55 | 16,368,508 | `25132df2c591828ba94156e77abe3cdcce85f226324ea7fa3af2e458b973064b` |
| [f1be1d3 · 2019-11-09 22:11:25Z](https://github.com/OpeningDesign/Aalseth_Residence/commit/f1be1d31ac9a56aaa7d4ba490ac3f43afa80aa89) | 2019-11-09 16:10:54 | 16,457,161 | `8ba1a6debcfd3692715de26c7351220e7943683ec111bacdfb79bc05b1343432` |
| [70e393f · 2019-11-10 02:43:39Z](https://github.com/OpeningDesign/Aalseth_Residence/commit/70e393fddbe19b5e1679150c99327367d3f7b48c) | 2019-11-09 20:40:26 | 16,515,675 | `16890fd7fd4e2cbc23afebdd1b387e97d05bf189db574ceb2fb6f5c6c9d0abd3` |

Path: `Models & CAD/BIM/3196 Aalseth Lane.ifc`; pinned [first bytes](https://raw.githubusercontent.com/OpeningDesign/Aalseth_Residence/b39c36248d0c167eaf014ea25ca3af12ad074e17/Models%20%26%20CAD/BIM/3196%20Aalseth%20Lane.ifc), [middle bytes](https://raw.githubusercontent.com/OpeningDesign/Aalseth_Residence/f1be1d31ac9a56aaa7d4ba490ac3f43afa80aa89/Models%20%26%20CAD/BIM/3196%20Aalseth%20Lane.ifc), [last bytes](https://raw.githubusercontent.com/OpeningDesign/Aalseth_Residence/70e393fddbe19b5e1679150c99327367d3f7b48c/Models%20%26%20CAD/BIM/3196%20Aalseth%20Lane.ifc). Older Nov 8 commit (25.75 MB) and latest Nov 13 commit (18.89 MB) exceed current 16 MiB cap.

### Actual baseline product comparison (before subsequent unit fix)

Executed the existing `app.core.ifc_products.inspect`, `app.core.ifc_product_delta.compare` and `export` with exact original first/last source bytes from pinned URLs in a local Python environment. No coordinate-frame assertion made. The product automatically extracts source facts, so no manual mapping configuration was necessary; confirming coordinate systems and interpreting scope/identity still require qualified human effort, not measured. No change truth was supplied by authors, so precision/recall or human work saved cannot be claimed.

- Independent raw IfcOpenShell counts: model IfcElement **1,113 → 1,183**, unique GUID intersection 1,056, 57 only-before, 127 only-after. Two common elements have differing raw Name in whole model; no assertion of engineering change or creation/deletion. This is not comprehensive change ground truth.
- Supported product scope: **197 each** (34 doors, 46 windows, 33 furnishings, 25 flow fittings, 41 flow segments, 18 flow terminals); 197/1,113 = 17.7% and 197/1,183 = 16.7% of all IfcElements. 197 unique identities, 179 explicit types, all 197 unique storeys, zero direct rooms, zero boundary candidates in each.
- First/last compare: 192 matched no detected changes, five only-before and five only-after (four doors and one window on each side), zero reported changed facts; **562 unresolved comparisons**: 192 missing/ambiguous explicit room target, 192 coordinate frame not confirmed, 150 unit/length facts unresolved, 18 type assignment unresolved, 10 counterpart not observed. Presence-only rows are not proof creation/deletion. First/middle and middle/last comparisons returned same aggregate counts.
- Existing comparator runtime 4.816 s first/last, verified ZIP recomputation 4.190 s, output 39,938 bytes; inspect about 3.10 / 2.44 s. Intermediate comparisons 5.72 / 4.53 s. Hardware-local machine latency only, excludes network, operator and QA.
- **Critical interoperability finding:** all 160 explicit named dimensions per revision lack metre conversion, although the source explicitly encodes FOOT using a conversion-based unit with ratio 0.30480000000000002 to an SI metre. All 197 supported instances have an actual IfcLocalPlacement yet zero origins resolved by the product. The worker admits length-measure conversion components but not IfcRatioMeasure. Both original files expose identical unit definition. Correctly validate positive finite ratio on an explicitly typed length conversion, recursively verify underlying length unit and dimensional consistency, don't infer conversion from name. This is a blocker for standard imperial exports; subsequent fix must be independently tested before claims. Coordinate frame is still not confirmed simply because units resolve.
- The source model's supported product GUID churn is a visible identity gap. Do not match by Tag/name silently; any proposed match must remain candidate with explicit approval and collision/alias checks. Scope cannot claim all-element model equivalence, and these three revisions are not three distinct customer projects.

### Remediation measured on the exact same originals
After dimensional validation of explicit `IfcRatioMeasure` conversion to SI METRE, each revision converted **160/160** typed lengths (previously 0) and resolved **197/197** explicit local origins (previously 0). Origins agree with the independent IfcOpenShell placement utility (maximum observed absolute error ~5.7e-14 m) and values with independently obtained project scale. The unresolved comparison count falls **562 → 412**, exactly the 150 unit abstentions; remaining 192 coordinate-frame, 192 spatial, 18 type and 10 identity abstentions are retained. No common frame asserted; 192 exact matched products report zero supported changed facts and five only-observed each side. This is not comprehensive equivalence or ground truth. Final comparator ~5.57 s on local shared host. See `scripts/benchmark_ifc_aalseth_holdout.py`, provenance and regression tests. Explicit conversion only, no name-derived scales, invalid exponents/chains/offset rejected.

### Reproduction (read-only; no model files committed)

Use current repository backend and Python dependencies, online authorized public fetch. Check digests before compare. The following example scores current product behavior; after code changes results can legitimately differ.

```python
import hashlib, urllib.request
from app.core.ifc_product_delta import compare
base = "https://raw.githubusercontent.com/OpeningDesign/Aalseth_Residence/"
path = "/Models%20%26%20CAD/BIM/3196%20Aalseth%20Lane.ifc"
spec = [
    ("b39c36248d0c167eaf014ea25ca3af12ad074e17", "25132df2c591828ba94156e77abe3cdcce85f226324ea7fa3af2e458b973064b"),
    ("70e393fddbe19b5e1679150c99327367d3f7b48c", "16890fd7fd4e2cbc23afebdd1b387e97d05bf189db574ceb2fb6f5c6c9d0abd3"),
]
blobs = []
for commit, digest in spec:
    with urllib.request.urlopen(base + commit + path, timeout=45) as response:
        data = response.read(16 * 1024 * 1024 + 1)
    assert len(data) <= 16 * 1024 * 1024
    assert hashlib.sha256(data).hexdigest() == digest
    blobs.append(data)
r = compare("before.ifc", blobs[0], "current.ifc", blobs[1], False)
print(r["coverage"], r["changed_facts"], r["unresolved_comparisons"])
```

## Further public benchmark candidates

- [Nordic Innovation BIM4LCA files and attribution](https://www.nordicsustainableconstruction.com/knowledge/2024/august/bim4lca-files), CC BY-SA 4.0 (2024), professional design team original example buildings; [official methodology](https://pub.norden.org/us2024-439/8-bim-models-supporting-the-bim-based-building-lca.html) documents permit and as-built phases, external type/material spreadsheets and IFC4, but not actual constructed buildings. ZIP [ARCH](https://www.nordicsustainableconstruction.com/Media/638593249820446520/ARCH.zip) is 1,579,459,850 bytes, supports HTTP range. Read only 65,536-byte central-directory tail (HTTP 206); confirmed named same-tool Revit permit/as-built pairs for housing concrete (80,243,925 / 80,459,189 bytes); housing timber (84,834,807 / 85,026,512); office concrete (82,294,444 / 83,761,311); office timber (80,494,660 / 81,357,305). All exceed product cap. No archive/member download or GUID assertion. Future streaming or isolated size-budget exploration with explicit permissions only; do not simply increase public limit. External Excel type records particularly relevant to release-integrity thesis; not yet examined.
- [Schependomlaan publisher archive](https://github.com/OpeningDesign/DataSetSchependomlaan), [TU Eindhoven study appendix](https://research.tue.nl/files/46926307/844160-1.pdf#page=133) describes dated weekly Synchro IFC planning snapshots (June 26 to Sept 11), design models and schedule. Distinguish scheduling snapshots from designer revisions, export transforms spatial/property structures, and author data scope requires license verification (not used).
- [IFC-Bench](https://huggingface.co/datasets/ifc-bench/ifc-bench) explicitly licensed per model; dataset tags are benchmark releases, not necessarily design revisions. Use pinned original model source, not tag labels as change dates.
- [BuildingSMART Community samples](https://github.com/buildingsmart-community/Community-Sample-Test-Files) and [Certification datasets](https://github.com/buildingSMART/Certification-datasets) are implementation fixtures. This independent actual pair supplements rather than replaces their synthetic test value.

Competitive red team: [BIMpedia Model Compare](https://bimpedia.org/tools/model-compare/) free browser data-only GUID matching with Excel/PDF/Word export; [IFCdelta](https://github.com/BIMvoice/ifcdelta) MPL-2.0 browser geometry/data/version diff; [Maris Stella comparison writeup](https://marisstella.app/writing/what-changed-between-two-ifc-revisions/) independently identifies this same author dataset and claims cross-GUID matching via unique Revit Tag; not independently verified here. Generic IFC diff is already commodity. Wedge remains approved multi-artifact release closure, source-bound accountability and recurring evidence reporting, not diff alone.
