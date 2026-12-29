# IFC runtime: bounded parallel extraction without re-signing old sheets

## Problem and measured result

Integrated reissue verifies both uploaded IFC versions against the recipe and renders only changed sheets. It must reconstruct baseline content hashes; skipping old geometry or trusting a client manifest is not acceptable. The expensive part was two sequential native kernels.

Controlled comparison using public redacted BSI (2020) Medical-Dental Test Files, CC BY 4.0 (source and attribution in scripts/benchmark_anchor_drafting.py), SHA-256 2ac970ce065ecac4e0c9e5f453a257169e90d0067f419b7e33533a64ef837880. Second model was a synthetic room label edit. Exact same runtime, sources and configuration; one observation under shared development-host load:

| Measurement | Result |
|---|---:|
| Room-only scan | 2.668 s |
| Two full model geometry extracts sequential | 50.128 s |
| Two full model geometry extracts, max two independent kernels | 25.740 s |
| Speedup for measured kernel stage | **1.947×** |
| Exact complete view dictionaries, same order, both models | Yes |
| Room-only versus full room records / omissions, both levels | Exactly equal on this specimen |
| Input triangles | 181,673 |
| Rooms by level | 153, 109 |
| Elements by level | 894, 608 |

Full view hashes remained ee25f78035dedb1c2fd857dff21b903f7af1598081d3c97d8f87661c02cd4306 and 78348e1203bfff52b426b18027e97f0602c168b4e583405ec4b8a26c53c46130. No artifact is redistributed. This is not professional drawing QA, human work saved, or a production concurrency SLA.

**Rejected optimization:** a single IFC iterator configured with 3 threads measured 7.83 s vs 23.86 s with one thread, but changed the output order of element/room/omission records. Records were equal when sorted by STEP ID, however existing content hashes include original ordering. Sorting or enabling threaded iteration by default would invalidate legacy signatures and jeopardize repeatable reissue. Keep the worker iterator single-threaded; parallelize independent sources only. A future versioned canonical-signature migration needs old-issue reconciliation and independently verified artifact metadata. We also deliberately retain a separate room-only scan rather than assume exact room-only/full geometry equivalence across all IFC exports; same bytes and same extraction configuration can be safely deduplicated.

## Runtime policy

- Exact (source SHA-256, geometry configuration hash) deduplication in caller-owned request-local dict; no cache, uploaded data, or geometry across requests.
- Independent IFC kernels prefetch concurrently, bounded to 2; output processing remains in original source/sheet order. A failed extraction does not commit partial results into the request cache.
- Initial anchored export / schedule export reuse the already confirmed catalogue to serialize the baseline recipe, avoiding one redundant model parse and room scan.
- Process-local admission gate before starting the native IFC geometry subprocess. A full queue waits at most 15 s and returns a clear retryable message. Child retains existing 90 s wall, 75 s CPU and 3 GiB address-space ceilings.
- Default 2 kernels only when detected host/container memory >=8 GiB and CPU availability >=2; otherwise 1. Set ARCHITECT_IFC_MAX_KERNELS=1 for small or shared deployment, 2 for explicitly provisioned capacity; values capped at 2. Missing detection defaults conservatively. This is process-local, not a cross-container scheduler: one ASGI worker per resource budget is recommended until shared admission across all CAD/IFC/OCR workers exists. Multiple web workers multiply the max possible children. Memory limits are ceilings, not reservations.
- Preview and export are independent authoritative requests. They intentionally recompute; no long-lived sensitive geometry or speculative approval token. Browser/server network upload time remains outside this kernel benchmark.

## Reproduction

    python scripts/benchmark_ifc_runtime.py /path/to/licensed/clinic.ifc
    cd backend
    python -m pytest -q tests/test_ifc_runtime.py tests/test_plan_compiler.py tests/test_anchor_drafting.py tests/test_anchor_revision.py tests/test_project_reissue.py tests/test_issue_assembly.py

The tests cover identical-source deduplication, distinct configuration isolation, atomic cache update on failure, concurrent independent calls, gate saturation and release, project reissue with unchanged exact source, and avoiding repeat catalogue scan. The existing worker order and content signatures are unchanged.

## IFC parser transport hardening

Both metadata (`inspect_spaces` / `prepare_ifc`) and documentary geometry (`geometry`, including room-only catalogues) now share the same process-local IFC admission gate. Native processing has a fixed environment containing only UTF-8 locale and explicit single-thread numerical-library controls; no inherited `HOME`, credential variables, Python module path or dynamic-loader overrides. The absolute interpreter path is used with `-E -s -B`; installed system/venv dependencies must work without custom library-path variables. This is deliberately Linux/POSIX-oriented and fails closed if the worker cannot establish its CPU/address-space ceilings.

| Worker | CPU ceiling | Address space | Wall timeout after admission | Maximum stdout JSON |
|---|---:|---:|---:|---:|
| Metadata | 10 s | 2 GiB | 15 s | 32 MiB |
| Geometry (all modes) | 75 s | 3 GiB | 90 s | 64 MiB |

Metadata limits of 16 MiB input / 2,000 spaces and geometry limits of 16 MiB input / 3,500 elements / 2,000 spaces / 500,000 triangles / 100,000 non-room segments / 8 views still apply. Geometry headers are limited to 4,096 bytes including newline. JSON limits are transport limits, not estimates: parent reads bounded chunks, kills/reaps the child if the limit is exceeded, and only decodes JSON after successful bounded completion. This matters because very long metadata strings or repeated room polygons and omissions can exceed a practical response budget without exceeding the count of spaces or non-room segments. Valid outputs within those constraints keep their previous structure, ordering and content signatures. Oversized results are rejected; there is no partial recovery or silent truncation. Child stderr is discarded instead of accumulating or logging potentially sensitive parser diagnostics. No input or response is persisted in temporary files.

This is not an OS sandbox, an authorization boundary, or aggregate API memory limit. The parser still runs under the service account and can access its allowed filesystem or network; environment filtering does not prevent native code from reading files or inspecting other same-user processes. Production deployment should use separate least-privilege workers / containers without mounted secrets, no outbound network, read-only application files and a cgroup memory/CPU/PID budget. If using multiple web workers or replicas, each has its own 1–2 admission slots. JSON decoding and request-local model dictionaries can expand substantially beyond serialized response size; limit concurrent HTTP requests/uploads separately, bound request bodies at the ingress, and budget for downstream DXF/PDF rendering, CAD and OCR independently. The 15-second gate wait limits individual wait duration, not the number of waiting HTTP requests; multi-worker deployments should use shared admission or an external bounded job queue before advertising a capacity SLA.
