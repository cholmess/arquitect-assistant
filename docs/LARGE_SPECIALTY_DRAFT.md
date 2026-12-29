# Dedicated one-storey IFC specialty documentary draft (experiment)

This is a **standalone existing geometry extraction experiment**, not a
structural/MEP engineering design generator. It does not size or route
systems, infer symbols or dimensions, infer technical discipline from class,
check clashes, certify geometry, or approve construction. No architecture
overlay, cross-model registration, official office template, actual sheet
revision, professional identity or signature is fabricated. The generated
title clearly says DOCUMENTARY DRAFT / REV UNVERIFIED.

## Separate operator path, default off

Ordinary application and geometry input cap stay at 16 MiB per IFC; no normal
API/front end/Nginx/proxy route is extended. This route exists only in the
dedicated Linux loopback operator service already requiring its private bearer
digest, explicit 8GiB/2CPU/one-worker host attestation, and visible capacity
checks. In addition explicitly enable:

    export ARCHITECT_LARGE_IFC_SPECIALTY_DRAFT=true

Launch the dedicated service with the exact localhost/no-proxy/no-access-log
instructions in [LARGE_IFC_LOCAL.md](LARGE_IFC_LOCAL.md). It shares the sole
execution/upload/download permit with the existing sync/async large IFC jobs.
Only same-host direct operator use; no multi-tenant, public service or cloud
storage. No deployment is performed.

Run the local CLI (prompts private bearer; no remote URL or credential
argument; streams exact source SHA and bytes):

    python scripts/large_specialty_client.py ./Clinic_Structural.ifc
    python scripts/large_specialty_client.py ./Clinic_Structural.ifc \
      --config ./explicit-storey-draft.json --output ./draft.zip

First command returns explicit storeys, STEP IDs/GUIDs, direct containment
counts/classes, raw elevation and explicit placement origin in SI metres when
available. Elevation/placement does not imply what cut or view is appropriate.
Second command requires exact unique selected GUID + STEP ID, explicitly
declared level, discipline label and section/projected-band mode; band and cut
in project world SI metres, nominal paper/scale, and confirmation of direct
storey-only scope. Operator chooses these; no inferred framing or engineering
geometry.

Example benchmark request for **this licensed reference source only**:

    {
      "schema":"large-specialty-draft/v1",
      "storey_guid":"050AJY0PT2cvfLDNQneXtu",
      "storey_step_id":5568,
      "level":"Second Floor",
      "discipline":"estructura",
      "mode":"projection",
      "section_z":5.77,
      "band_bottom":4.57,
      "band_top":9.25,
      "scale":200,
      "paper":"A2",
      "confirm_explicit_storey_scope":true
    }

The opt-in dedicated endpoints are POST
`/api/v1/large-ifc/specialty/storeys` and `/api/v1/large-ifc/specialty/generate`.
Both consume one raw `application/octet-stream` IFC, one exact Content-Length,
name and mandatory SHA-256 headers (`X-IFC-Name`, `X-IFC-SHA256`).
Generation also requires bounded ASCII JSON `X-Draft-Config`. No multipart,
compression, chunking, browser Origin or proxy forwarding. Guards reject
unauthorized headers before body. Size and hash exact, unique config keys,
no external file path or reference. Result ZIP contains only specialty.dxf,
specialty.pdf, manifest.json. CLI independently checks exact source/config,
manifest self digest and member SHA before exclusive-create output; no
automatic output/source retention. Response send bounded to 30s.

## Scope and resource controls

One explicit direct `IfcRelContainedInSpatialStructure` into selected
`IfcBuildingStorey`, not proximity/elevation guessed containment. Elements
belonging to other spatial targets, absent/ambiguous containment, invalid
identity, missing representation, no mesh/section and out-of-band geometry
are enumerated, never silently assumed present. Opening entities excluded
from documentary `IfcElement` scope as in existing worker. Direct selection
can omit systems crossing storeys or elements spatially contained under spaces,
assemblies or other hierarchy. Even high selected-element coverage is **not
whole-level coverage**.

Dedicated-only worker has source ceiling 96 MiB, 12M lexical reference-marker
cap, 250k roots, 10k model elements, 100 storeys, 400k containment edges,
3,500 selected elements, 500k triangles, 50k output segments, 48 MiB max
package or 2 MiB storey catalog, and 4 KiB request config. CPU limit 75s,
address-space 3 GiB, transport wall 90s; same sanitized native pipe, one worker,
single-thread iterator and Linux parent-death guard. A one-second watchdog
requests cancellation on detected capacity loss or client disconnect during
worker operation; ASGI cancellation signals and waits through child reap
before permit release. JSON/ZIP output bounded, no native source staging.
This is resource isolation, not an operating-system sandbox or hard real-time
SLA. No output if empty or outside selected geometry, exact declared paper
does not fit, or PDF vector readback count does not match DXF paths.

Manifest binds exact source name/SHA, schema, explicit length units, selected
level, config, included per-GUID/STEP/containment/mesh evidence, all omitted and
unselected element IDs/reasons, nominal extent, exact segment digest and
artifact hashes. DXF modelspace editable LINEs in metres with original IFC
source SHA/GUID/STEP XDATA and nominal paper viewport. PDF uses the existing
documentary frame/scale with dedicated explicit separate move/line commands
to 8 decimal places in paper points, no implicit path closure. A reread
verifies native PDF line-count; not pixel visibility or full source fidelity.

## Real licensed bounded experiment, observed

Source: BSI (2020) "Medical-Dental Test Files," buildingSMART International.
[Publisher directory/license CC BY 4.0](https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/9246c02f479e39f928ce11545f89c9b53023a932/IFC%202.3.0.1%20%28IFC%202x3%29/Medical-Dental%20Clinic).
Publisher describes redacted real building base with simulated specialty
consultant models; not actual engineering authorizations. Exact Structural
LFS pointer at that commit, SHA-256
`325287b375f154dc79504c4bbf67b40c501f458f23a8c4ba13b27171e00533d8`,
19,058,175 bytes, verified exact length/hash. Source retained locally only
for authorized evaluation; no source or derivative PDF/DXF published. The
ordinary geometry cap rejects this source by size.

Actual IFC2X3 catalog: explicit SI metre unit, 20,432 roots, 1,087 in-scope
non-opening elements; 1,075 directly storey-contained, 12 without direct
containment, four storeys (Roof Main 29, Second Floor 386, TOF Footing 197,
First Floor 463). Selected Second Floor GUID + STEP above at explicit
placement elevation 4.57m. Exploratory narrow 4.3–4.9m projection: 57
included, 2,364 segments, 327 outside band, 2 no representation. It is a
partial view, not an inferential floor framing sheet.

Full operator-declared 4.57–9.25m projected band, A2 1:200, actual dedicated
endpoint ASGI harness, no deployed socket/production proof:

| Measured | Result |
|--|--|
| Catalog / complete ZIP generation | 4.52s / 32.73s |
| Total child CPU (both requests) | 36.92s |
| Sampled peak parent / child / simultaneous RSS | 122 / 469 / 590 MiB |
| Native children | 2 distinct sequential, 0 unreaped |
| Explicit selected / included / omitted | 386 / 384 / 2 missing representation |
| Other model elements not selected | 701 (689 other explicit targets, 12 no direct containment) |
| Triangles / documentary segments | 151,844 / 13,117 |
| ZIP size | 278,291 bytes |
| Exact segment content digest | `8b1b1d6831fb7f4580e3f069e33775d0b966a94e97eb9170c1346d75bcad5b88` |
| Independent DXF XDATA/modelspace and manifest | All 13,117 exact source-bound lines |
| Independent PDF vector path endpoint accounting | All 13,117 mapped to DXF paper transform; max deviation 0.00007906pt |
| Independently sampled original elements | 3 exact STEP/GUID/class/unique selected relation and mesh XY/z envelope |

First full-band run of ordinary PyMuPDF Shape helper produced 13,117 DXF
lines but only 13,113 re-extracted PDF line records because its six-significant-
digit serialization/implicit path closure did not preserve all tiny lines.
This was a **failed exact correspondence check**, not a success to advertise.
Dedicated-only high-precision explicit move/line emitter corrected it and
fails closed if line count differs on reread; ordinary compiler unchanged.
Independent benchmark maps all endpoints against DXF and checks multiplicity;
sample original mesh envelope test is partial, not proof of every triangle
or semantic drawing correctness. RSS sampling may miss peaks/double-count
shared pages and excludes independent post-result source re-read; this was
not an isolated production capacity or throughput study. No labor-saving or
paid-user validation. No claim that projected structural framing is an
engineered structural plan.

Reproduce with the already acquired exact source, no downloader:

    python scripts/benchmark_large_specialty_draft.py ./Clinic_Structural.ifc --full-band

Synthetic regression actual >16 MiB padded source, unique explicit level,
unselected elements/no containment, existing native geometry extraction,
exact output SHA, independent line/mesh spot-check, ordinary API/cap
unchanged, unauthorized/default-off, stale source/step, malformed framing
and runtime cancellation. Seven dedicated tests green after emitter
correction; previous focused ordinary/dedicated/async suite 57 green.
Independent QA for malformed STEP identity is separate and mandatory before
integrating this experimental operator route. No generalized specialty
coverage claim: HVAC/plumbing and real commercial project IFC files may
exceed mesh/CPU/segment limits or lack direct containment, and must abstain.

### Independent identity safety and second licensed HVAC model

Independent QA found two additional fail-open conditions before integration:
duplicate STEP definitions can bind multiple apparently unique storey GUIDs
to the same #STEP, and nested conversion-based length units can be resolved
as metadata yet be misinterpreted by IfcOpenShell geometry. The dedicated
worker now lexically checks exact STEP definition IDs against parsed entity
IDs, rejects duplicates, blocks unsupported nested conversions, and explicitly
counts excluded opening elements. Ordinary IFC paths are unchanged.
Catalog/generation requires supported explicit SI or verified single
conversion-based units. Operator-provided `level` is an alias in the request;
generated draft title shows the actual source storey name if safe, else STEP,
plus source SHA prefix and STEP. The operator alias cannot replace source
identity in the title.

Second sequential source, same publisher/license/commit as above:
`Clinic_HVAC.ifc`, 26,914,597 bytes, SHA-256
`39c88a79f48fbe56da86afb0fb3ebd188f8930df3df7dbfbd9ecaa535aaeab9b`.
Explicit SI millimetre unit, IFC2X3 86,629 roots, 3,704 in-scope non-opening
elements, no missing or ambiguous direct containment in this model.
Second Floor STEP 6766 / GUID `3bBuD8vl95iwV9GcGhnykT`, explicit placement
origin 4.57 m. Exact same declared band 4.57–9.25 m, A2 1:200 projection,
after independent STEP/unit guard:

| Measured | HVAC direct storey scope |
|--|--|
| Catalog / complete package generation | 6.15s / 19.01s |
| Total child CPU | 24.84s |
| Sampled peak parent / child / simultaneous RSS | 137 / 659 / 796 MiB |
| Children | 2 distinct, 0 unreaped |
| Selected / included / selected omitted | 689 / 684 / 5 outside declared band |
| Unselected | 3,015 explicit different spatial targets |
| Triangles / line segments | 80,644 / 15,493 |
| Package size | 426,874 B |
| Exact segment content SHA | `f7fdb110690d448d11d7b9bc7e48e9f66386b848776bf6af1767180d4510375b` |
| All DXF line + PDF endpoint reread | 15,493 each, max deviation .0000791pt |
| Source envelope/identity/containment spot-check | 3 elements |

Reproduce with `python scripts/benchmark_large_specialty_draft.py ./Clinic_HVAC.ifc --model hvac --full-band`.
No original or derived model published. Generating a plausible documentary
draft from selected existing duct/flow geometry is demonstrated, not verified
HVAC design/physical correctness. Most fittings/terminals were outside the
**direct** storey selection, even though they belong to the floor through
explicit space ancestry.

Read-only independent relationship audit (no geometry expansion): all 2,114
other-target HVAC elements reside directly in IfcSpace with exactly one
explicit aggregation ancestry to a storey, with no inferred elevations.
First floor 1,199; Second 912; Roof-Mech 3. Classes across all spaces: 1,552
IfcFlowFitting, 437 IfcFlowTerminal, 114 IfcFlowController, 8
IfcFlowMovingDevice, 3 IfcEnergyConversionDevice. Thus direct-only Second
Floor 689 is only 43.0% of the 1,601 potentially direct+uniquely aggregated
space-contained elements; 912 (57.0%) are excluded intentionally. This is
a material product limitation, not an excuse to silently widen scope.
A separate opt-in exact space ancestry mode would need independent
cycle/multi-parent/duplicate/ambiguous identity checks and the same resource
ceilings before being evaluated. No complete HVAC drawing claim.

### Plumbing falsification: catalog succeeds, full level draft abstains

Third sequential public LFS source, same publisher/commit/licence:
`Clinic_Plumbing.ifc`, 55,834,520 bytes, SHA-256
`e662a8d0273694b745a313fc18ee8d4916db03453caa8f9d00d4d80b62bb6e23`.
Exact source verified; actual catalog after duplicate/unit/aggregate ZIP
budget QA succeeded. IFC2X3 157,439 roots and 6,587 non-opening elements,
all directly contained in spatial storeys, explicit SI millimetres. Level 2
STEP 26418 / GUID `1VB9G8xuL3MArqCPoqhSDK` at explicit origin 4.57m,
1,397 direct elements (1,012 flow segments, 310 fittings, 45 terminals,
29 controllers, 1 storage). Selected same operator-declared 4.57–9.25m
band and nominal A2 1:200 projection for comparability, not guessed upper
storey or technical plan. Source is mixed Plumbing, so operator label
`otra` is deliberately generic, not a claim all elements constitute potable
water or sewer.

Actual bounded endpoint catalog 12.79s, generation **HTTP 422 abstention
after 79.77s**, generic dedicated geometry worker limit error. Peak sampled
parent 193 MiB, child 1,067 MiB, simultaneous sum 1,259 MiB; two children
reaped, zero artifact ZIP/partial result. Exact terminating resource not
established; the benchmark did not retain child exit code or separate CPU
for this negative run, so timing alone is not proof of CPU-limit cause.
No authoritative included-element/segment count can be reported. No narrower
band/scale, tessellation reduction, cap increase or partial retry to force a
positive. Stop this heavy-source experiment, despite source catalog success.
Reproduce with the exact local source, `--model plumbing --full-band`.
Public model source/outputs not published.

Conclusion: this opt-in safe path demonstrates existing structural and HVAC
documentary geometry only in declared tested scopes (including separate
exact descendant HVAC scope). It specifically **fails to produce the tested
full-band plumbing draft** within the same bounds. No claim of all specialties
or all office IFC coverage. The next product decision is real-office artifact
workflow evidence and whether a professional explicitly chooses smaller
documentary scopes, not secretly relaxing limits or designing missing systems.

### Plumbing bounded performance diagnosis (not full draft)

After the full-band plumbing worker abstained, a separate offline profile used
exactly the pinned CC BY 4.0 source and same explicit Level 2 / 4.57–9.25m band.
Deterministic approximately 10% source STEP-sorted, class-stratified sample:
140/1,397 selected elements (3 controllers, 31 fittings, 101 flow segments,
1 storage device, 4 terminals), all 140 yielded meshes; 67 included in the
band, 83,723 triangles processed, 3,122 segments. No output package saved.
CPU time by stage (one run, 47.94s wall total, both projection variants):

| Stage | CPU seconds |
|--|--:|
| Read/hash | .07 |
| STEP scan and parsed identity | 1.78 |
| Native file parse | 6.50 |
| Inventory | 1.25 |
| Native iterator creation/init/get/next | 23.81 |
| Mesh validation | .10 |
| Existing silhouette projection | 6.96 |
| Experimental already-inside-plane clip bypass | 6.46 |
| DXF/PDF emission and readback | .34 |

Sample peak RSS 1,092,272 KiB. Both projection variants yielded identical
sorted line-coordinate lists for every sampled mesh; alternating evaluation
order reduces but does not eliminate cache bias. The candidate only skips an
existing clipping operation when all original vertices already satisfy that
plane's exact EPS comparison. It saved .50 CPU seconds (7.2% of projection),
not evidence of a meaningful enough full-band improvement. Native extraction
is the dominant sampled stage; fixed startup and highly variable mesh sizes
prevent multiplying these timings to estimate the whole model. No concurrency,
shape settings, cap or geometric semantics changed in production. Do not
interpret subset as a complete level. No second full-band run is justified by
this result. Keep the plumbing output abstention, with no partial package.

Reproduce using the already-acquired exact local input (no network, use only a
single isolated worker with sufficient resources):
`timeout -k 2s 90s python scripts/benchmark_large_specialty_profile.py Clinic_Plumbing.ifc`.
The script sets the same 75 CPU-second and 3 GiB address-space caps, checks
exact input hash and identity inventory, and reports only aggregate timings,
counts and equality. No raw source or derivative is published. This diagnostic
is not a product route, a capacity guarantee, or engineering validation.

A separately bounded source-read-only system-scope investigation found that
this exact IFC2X3 plumbing model has **zero IfcSystem entities and zero
IfcRelAssignsToGroup relationships**. All 1,397 directly contained Level 2
elements therefore lack explicitly assigned IFC system membership. No exact
potable/sewer/vent system selection can be offered for this specimen. Inferring
systems from class, name or presentation layer would not be source-declared
membership, and artificial chunks would not constitute a coherent system
sheet. No system extraction endpoint or additional full draft attempted.

## Electrical reference benchmark: existing authored geometry
Pinned exact **BSI (2020) Medical-Dental Test Files, buildingSMART International**,
[CC BY 4.0 publisher README](https://github.com/buildingsmart-community/Community-Sample-Test-Files/blob/main/IFC%202.3.0.1%20%28IFC%202x3%29/Medical-Dental%20Clinic/README.md).
The building is a redacted real clinic; this independently authored specialty
test model simulates consultant deliverables, not an operating customer's
electrical plan. Reused the earlier verified local source without changing
its bytes: `Clinic_Electrical.ifc`, 6,800,204 bytes,
SHA-256 `70c436de1f1e8a860acfba61b68da1c9243d18dcbbddb98b88b550a642d95d32`.
No source file, transformed geometry, DXF or PDF is redistributed. The
operator-generated derivative is an existing geometry projection only.

Both explicit operator runs selected **Level 2** IFC GUID
`1VB9G8xuL3MArqCPoqhSDK`, STEP #2792, metre SI units, declared world
origin (0,0,4.57000000000449)m. The next catalog level is Roof - Main, 9.25m.
Selected documentary band 4.57–9.25m, projection with explicit section
parameter 5.77m, A2 1:200. These are deliberately declared benchmark frame
choices, not inferred appropriate plans or elevations. The catalog records
2,118 model elements, 2,089 uniquely aggregated space descendants and 29
direct storey elements. Level 2 expanded selected classes are 919
IfcFlowTerminal, 14 IfcBuildingElementProxy, 2 IfcFlowMovingDevice, and 1
IfcFlowStorageDevice; no inference of specific device functions or
circuits from these class labels.

| Result | Direct | Explicit direct + space ancestry |
|---|---:|---:|
| Selected / emitted elements | 14 / 14 | 936 / 936 |
| Selected omitted | 0 | 0 |
| Unselected other scope | 2,104 | 1,182 |
| Authored mesh triangles | 3,468 | 188,866 |
| Verified DXF/PDF path occurrences | 328 / 328 | 10,894 / 10,894 |
| Catalog / generation seconds | 2.74 / 2.38 | 2.74 / 31.25 |
| Peak sampled parent + child RSS KiB | 389,996 | 437,620 |
| Package bytes | 39,356 | 269,271 |

All emitted DXF lines/identity tags and original ordered segment hashes
matched; all projected PDF path endpoints/multiplicities matched independently.
Expanded case checked all 936 STEP/GUID/containment/aggregation chains and 5
source mesh envelopes; max PDF endpoint deviation 0.0000792 pt. The expanded
out-of-scope population is 1,167 elements in other storey ancestry and 15
direct other spatial target. No process remained unreaped. No cap or source
compatibility change. Aggregate exact measurements:
`scripts/benchmark_results/large_specialty_electrical.json`.

Reproduce using the independently obtained exact licensed local source:
```sh
python scripts/benchmark_large_specialty_draft.py /path/Clinic_Electrical.ifc --model electrical --full-band
python scripts/benchmark_large_specialty_draft.py /path/Clinic_Electrical.ifc --model electrical --full-band --with-spaces
```
This confirms documentary rendering under the explicit scope on this one
reference model. It does not validate circuit connectivity, load sizing,
code compliance, symbol correctness, whole-level/whole-building coverage,
source alignment, print fidelity, actual installation or electrical safety.

## Different plumbing reference benchmark: Duplex Apartment
The prior 55.8 MB Clinic Plumbing full-band scope abstained under its
existing limits; no retry or cap raise. Instead the independently authored
educational two-storey Duplex Apartment plumbing coordination test file
was obtained from the pinned publisher repository, **BSI (2020) Duplex
Apartment Test Files, buildingSMART International**:
[CC BY 4.0 license and attribution at exact commit](https://github.com/buildingsmart-community/Community-Sample-Test-Files/blob/9246c02f479e39f928ce11545f89c9b53023a932/IFC%202.3.0.1%20%28IFC%202x3%29/Duplex%20Apartment/README.md).
The publisher identifies the model as a sample of simulated consultant
deliverables. It was originally published in Germany and archived by US
CERL/NIBS; this is a neutral technical reference dataset, not a target
market or real client project.

`Duplex_Plumbing_20121113.ifc`, 31,556,138 bytes, exact LFS SHA-256
`abfaf5c0979b6b4b05182aec7ada8945374bdb414db76c763724d549b41b212b`;
source unchanged, downloaded temporarily and deleted after benchmark.
No source, derivative or inferred design redistributed.

The catalog had 498 elements and explicit SI millimetres (0.001 m). Level 2,
STEP #65, GUID `0o8nNAbaT5OQLV8C9mNFlV`, placement origin z=3.1m, next
catalog Roof z=6m, 201 unique direct elements and zero space descendants
on selected level. Operator explicitly declared band 3.1–6.0m, section
parameter 4.2m, existing projection at A2 1:200. Mixed plumbing scope label
`otra`; the source was independently counted as zero IfcSystem and
zero IfcRelAssignsToGroup, so no water/waste distinction, system grouping
or routing was inferred. Selected classes: 123 IfcFlowSegment, 56
IfcFlowFitting, 10 IfcFlowController, 8 IfcFlowTerminal, 2
IfcEnergyConversionDevice and 2 IfcFlowMovingDevice.

Actual dedicated worker: **144 / 201 emitted, 57 selected omitted outside
the declared band**, 297 different explicit spatial target excluded. 130,058
authored mesh triangles yielded **5,918 DXF and 5,918 PDF paths** with
independent exact segment hash and endpoint/multiplicity check; PDF
max endpoint deviation 0.0000640 pt. Independent emitted source
STEP/GUID/containment check 144, sampled source mesh envelopes three.
Catalog 7.69s, generation 42.02s, sampled peak parent + worker RSS
811,176 KiB (~792 MiB); two worker children, zero unreaped. Package
152,829 B; no cap change, no rerouting or design. The 57 band omissions
are explicit, not failures hidden by selection or claims of full level.
The actual fixture is one educational sample, not validation of a
sanitary/plumbing design, safety, calculations, code, network connectivity
or installed construction.

Aggregate evidence:
`scripts/benchmark_results/large_specialty_duplex_plumbing.json`.
Reproduction with the independently obtained exact licensed source:
```sh
python scripts/benchmark_large_specialty_draft.py /path/Duplex_Plumbing_20121113.ifc --model duplex_plumbing --full-band
```
