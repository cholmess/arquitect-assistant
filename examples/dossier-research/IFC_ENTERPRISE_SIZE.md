# Enterprise-size IFC holdout: Nordic BIM4LCA

Source: Nordic Innovation (2024), [official BIM4LCA example models and license](https://www.nordicsustainableconstruction.com/knowledge/2024/august/bim4lca-files), CC BY-SA 4.0. Attribution belongs to the original project/design team led by Huvila Oy and managed by VTT, with Gravicon and Granlund; the [official report](https://pub.norden.org/us2024-439/8-bim-models-supporting-the-bim-based-building-lca.html) confirms the permit/as-built design phases and that these are not intended for construction. No bytes, derived models or source records were saved or redistributed. No customer data or outreach.

## Exact byte evidence

The official [ARCH.zip](https://www.nordicsustainableconstruction.com/Media/638593249820446520/ARCH.zip) is 1,579,459,850 bytes, ETag `"1dd634f5ecf660a"` at time of check. HTTP 206 accepted for suffix/explicit ranges. We read the 65,536-byte central directory tail, each selected 30-byte local header, then **only** the selected member's compressed payload, never the entire archive. Each response's range, total size and ETag validated; raw DEFLATE decompression bounded to the expected uncompressed member size plus one byte, end-of-stream and CRC32 checked. No archive extraction to disk.

| Member | Compressed B | Original IFC B | CRC32 | SHA-256 |
|---|---:|---:|---|---|
| ARCH/IFC/ARK_NordicLCA_Office_Concrete_BuildingPermit_Revit.ifc | 18,395,242 | 82,294,444 | 6c1367d4 | bc3bd3366a3c413ce74840300a590f59102b740118ef37898e906253b6b7c08d |
| ARCH/IFC/ARK_NordicLCA_Office_Concrete_As-Built_Revit.ifc | 18,850,874 | 83,761,311 | 36e8396f | b2f530eba8b4424c4542b98e9a2c7bbcc726367f21b2740f3074e4a6ce917382 |

Both IFC4, one identical project GUID `3ouQ3Qt35DSO9V22oLyIjV`, explicit SI millimetres. Header export times differ: 2024-08-12T12:41:15+02:00 and 2024-08-12T13:55:17+02:00. These are two externally authored **phase examples**, not dated real-world construction releases, and the same project GUID does not itself establish matching all product identities. No full product delta calculated in this experiment.

## Bounded, offline extraction experiment

Both members individually exceed the production 16 MiB input cap. That cap was **not changed**. An isolated test process called the existing `ifc_products_worker.extract(model)` directly, bypassing only the normal byte admission check; exact source bytes fed through stdin and parsed via IfcOpenShell. Used repo integration at commit `3dc05cd4e195fee5d3b00275eda472bcc0bffc1c`, original worker's unchanged 3,000 products / 250,000 roots / 400,000 edges / 100,000 facts constraints, RLIMIT_AS 3GiB, CPU 30s, child timeout 45s, outer 90s/member, numerical libraries single-threaded. One model/child at a time, no geometry kernel. The experiment serialized full worker result in memory for size measurement but returned only aggregate counts. Shared-host timing is indicative only.

| Result | Permit | As-built |
|---|---:|---:|
| Actual IfcElement | 13,389 | 13,354 |
| IfcRoot | 111,833 | 110,835 |
| Supported product instances | 1,002 | 1,006 |
| Unique supported GUID identities | 1,002 | 1,006 |
| Explicit type assignments | 1,002 | 1,006 |
| Explicit typed length facts converted | 2,205/2,205 | 2,223/2,223 |
| Explicit direct rooms | 438 | 438 |
| Explicit storeys | 933 | 939 |
| Explicit local placements | 1,002 | 1,006 |
| Serialized register bytes | 3,244,435 | 3,261,646 |
| Parse time (includes read/decode) | 8.547s | 8.179s |
| Product extraction + JSON serialization | 2.460s | 2.529s |
| Total child wall incl pipe/startup | 12.814s | 12.630s |
| Child peak RSS | 1,045.1 MiB | 1,056.3 MiB |
| Outcome under test constraints | success | success |
| Outcome on current product admission | reject >16 MiB | reject >16 MiB |

Discipline distribution for permit product scope: 269 doors, 265 windows, 144 sanitary terminals, 98 furniture, 51 electric appliances, 78 waste terminals, 1 flow terminal, 1 air terminal, 12 pipe segments, 43 light fixtures, 40 fire suppression terminals. As-built counts equal except 269 windows. Do not infer which specific windows changed or that other geometry is equivalent from aggregate counts. Supported fraction only 7.48% / 7.53% of all IfcElement instances: expected because this is a narrow named product register on a predominantly architectural package. No engineering correctness or precision/recall ground truth.

## Product engineering implications

- A 5x file-size increase was viable for this single controlled register workload at ~1.05 GiB kernel RSS, but IFC graph complexity, long text, malformed data, concurrent users and geometry may dominate byte size. This is not grounds to simply raise prod synchronous caps.
- A proposed enterprise large-model path should be explicit asynchronous work with resource-weighted admission, process isolation, one large worker per available budget, bounded input spool/stream/decode/output, deadline/cancellation, roots/products/edges/facts limits and failure-visible receipts. Persist source digest + algorithm version to reuse immutable extraction for a revision comparison/reverification, not trust client-supplied output. A sequential pair costs roughly 25s for these extracts alone; redoing them can cost another 25s before comparing, plus upload and QA.
- The product should continue smaller explicit role/product scopes even when enterprise IFC admission improves. This holdout has 93% of elements outside the current selected product register; expanded named class profiles should report coverage and fail closed on generic/ambiguous elements, not certify whole-model equivalence. The official accompanying external material/type spreadsheet is relevant for subsequent release-closure testing (not inspected here).
- Pilot acceptance still requires a customer-authorized real project, controlled comparison to incumbent workflow, all-artifact independent ground truth and human labor, actual recurrence/payment. These externally authored phase examples test feasibility and expose scale constraints only.
