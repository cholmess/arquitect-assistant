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

## Bounded document request admission (ASGI)

The document API has another earlier resource boundary: a file-size check made inside an endpoint occurs **after** FastAPI/Starlette has parsed the whole multipart form and potentially spooled many files. `DocumentAdmissionMiddleware` wraps the ASGI receive channel before parsing, without copying, buffering, saving, or replaying the body. All POST/PUT/PATCH requests to these document namespaces receive an aggregate wire-body ceiling (including form fields, boundaries and headers), distinct from the existing stricter file/type/count/JSON validation inside the endpoint:

| `/api/v1/` namespace | Request ceiling (MiB) | Largest planned input budget before overhead |
|---|---:|---|
| `upload` | configured `max_file_size` + 4 (default 14) | certificate upload 10 |
| `coordination` | 54 | 50 total across either review/emission comparison |
| `cad-revision` | 72 | 18 prior ZIP + 50 PDF; IFC/DXF schedules smaller |
| `plan-compiler` | 68 | 60 IFC + 2 contract |
| `cad-base` | 24 | 15 DXF + 2 contract or 15 + 0.75 schedule/template |
| `anchor-revision` | 40 | 2 × 16 IFC/DXF + 2 recipe |
| `issue-assembly` | 100 | 2 × 48 ZIP |
| `project-reissue` | 84 | 48 ZIP + 2 × 16 IFC |
| `issue-gate` | 56 | 50 documents + 0.5 CSV + config |
| `release-closure` | 12 | up to three 1 MiB documents + config |
| `ifc-products` | 22 | 16 IFC + config |
| `ifc-product-delta` | 40 | 2 × 16 IFC + config |
| `project-review` | 56 | 48 issue ZIP |
| other multipart POST/PUT/PATCH | 100 | conservative future-route fallback |

A single valid Content-Length over the ceiling produces HTTP 413 without reading the body. Missing Content-Length and valid chunked uploads work normally: each received ASGI chunk counts against the same ceiling; an over-limit chunk is never forwarded to the parser. Duplicate/non-decimal Content-Length or simultaneous Transfer-Encoding and Content-Length are rejected with 400; mismatches between declared and actual delivered body length also produce 400. The gate uses Starlette's multipart-error path so partially spooled files are closed on limit rejection or mid-upload disconnect, rather than replacing an incomplete form with truncated data. CORS remains outside this middleware so frontend clients can read the error detail. The existing endpoint validations still decide whether files and forms are valid. Limits are deliberately aggregate ceilings, not permission to exceed individual file limits.

Admission is non-queuing and held from before body parsing to the end of the response or exceptional/cancelled request. The process-local automatic default is two light document requests only when host/container detection finds ≥8 GiB, ≥2 available CPU **and** the configured IFC kernel limit is two; otherwise one. Set `ARCHITECT_MAX_DOCUMENT_REQUESTS=1` for a small/shared worker, or `2` for a dedicated provisioned one with two IFC slots. Other values are clamped to this range. Saturation returns 429 plus `Retry-After: 5` without consuming the rejected request body. Health checks, unrelated JSON APIs and CORS preflight do not consume these slots.

**Heavy request exclusivity:** full IFC generation (`/plan-compiler/generate`, `/generate-hybrid` and both anchor export routes), project/anchor revision preview/export and native CAD reissue routes atomically acquire the *entire* configured document budget. The optional anchor `build` flag is in the multipart body, so that endpoint is conservatively classified as heavy without parsing it. Two light requests can coexist on a 2-slot worker, but a heavy request never queues behind a light request, and it does not admit a competing document upload before its own response finishes. This is intentionally conservative: on the licensed clinic architecture + electrical two-model full generation burst (pre-fix, 2 document slots/2 IFC kernels), a single package took 81.14s; two concurrent heavy requests produced one successful package in 97.58s and one delayed kernel-busy 422 at 15.50s; a five-request burst produced one success at 98.13s, one 422 at 16.16s and three immediate 429s. Max observed native children was two and full burst peak process-tree RSS ~1,082 MiB; mixed heavy+Office reached three native children pre-fix. This demonstrated a partial-work/admission defect rather than a memory explosion. Heavy exclusivity removes that competing upload before it can read or parse the multipart body. Permit acquisition is atomic (no partial reservation) with release on timeout, invalid input, cancellation and ordinary completion. It is non-queuing, so a heavy request may still need a retry under continuous light traffic; no FIFO fairness or user/tenant prioritization is implied.

This is **not** an ingress rate limit, connection count, upload speed/deadline limit, aggregate byte/memory reservation, OS sandbox, or tenant quota. An ASGI server/proxy can buffer data before delivering the first chunk, and the framework still spools accepted multipart files as usual. Configure trusted reverse proxy/body-size/slow-upload timeouts, file-descriptor/temporary storage and total request limits, tenant authentication and quotas, and a shared admission scheduler across web workers/replicas as required. Every web worker has its own gate; multiple workers multiply the allowed in-flight operations. Native IFC, CAD, OCR and output rendering have separate resource controls and remain independently bounded only where those controls are implemented. Do not advertise a production capacity SLA until real concurrent load, CPU, peak RSS, disk spool use and proxy behavior have been measured.

## Legacy CIP/Cabida upload isolation

`/api/v1/upload/certificate` and `/validate-format` now submit their existing `PDFProcessor` extraction/validation to a bounded CIP process via the ASGI threadpool, so a large PDF or OCR operation no longer synchronously blocks the API event loop. The worker keeps the same PDF text extraction, OCR language (`spa`), regex extraction, required-keyword validation, and successful legacy response fields. It preserves the legacy invalid-document and unsupported-format responses. Both routes bound file reads using configured `max_file_size` (default 10 MiB); validation rejects an over-limit file rather than continuing to parse it. The independent CIP gate admits at most one concurrent process per web worker, returning 429 / Retry-After: 5 when occupied; the earlier aggregate document admission gate still applies.

The same bounded pipe transport as IFC runs the CIP worker with 30 s CPU, 2 GiB address-space, 45 s elapsed time, and 16 MiB stdout JSON maximum. Worker ceiling installation is fail-closed. The subprocess receives a fixed minimal environment (UTF-8, one-thread numerical limits, standard system executable path), with no inherited credentials. Spanish Tesseract must be installed in that standard path with system language data; a custom parent `PATH` or `TESSDATA_PREFIX` is intentionally not inherited. Pytesseract's temporary image/text files are restricted to a private per-request scratch directory; the parent removes that directory on both normal return and timeout/error. This is not a filesystem/network sandbox, and abrupt loss of the web process may leave OS temporary files until host cleanup (configure private tmpfs and cleanup policy in production). There is no long-lived CIP cache or file store. As before, raw extracted text is part of the requested legacy API response, not a security log. OCR subprocess descendants use the same process group so timeout termination covers the OCR child as well.

Regression tests compare a synthetic real PDF's complete API `certificate_data` and `preview_data` to the prior direct `PDFProcessor` output, test invalid and corrupted PDF cases, verify health remains responsive during blocked CIP execution, and verify both busy responses and per-request scratch cleanup after simulated timeout. The OCR equivalence test runs when Spanish Tesseract data and a deterministic font are available; the local development host without `spa` correctly skips it, while the repository CI installs `tesseract-ocr-spa`. This change does not make CIP parsing a professional compliance check or certify arbitrary malformed PDFs safe.
