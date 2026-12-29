# Dedicated, local-only large IFC product metadata pilot

The ordinary web API remains unchanged (16 MiB per IFC product register/version). There is no larger geometry compilation, drawing, native reissue, overlay, closure, cross-GUID identity matching, public route, or client UI in this increment. The large path is a distinct optional **operator service**, not mounted in the ordinary application or local pilot proxy. It is disabled by default; the existing public API/SPA cannot invoke it.

## Prerequisites and controlled invocation

Use a dedicated supported Linux host/container with **at least 8 GiB RAM, 2 CPU capacity, one API process, one instance**. The runtime checks visible physical/cgroup memory and CPU affinity/quota at startup and again before each authorized body; visible controller mount ancestry is included. Hidden cgroups, co-tenants, other processes, container ancestor constraints and replica count may not be detectable; explicit operator attestation is required, not evidence those limits are present. Do not turn it on for a shared or undersized deployment. No production deployment is included.

Generate a random 32-byte URL-safe bearer in a private terminal, store only its SHA-256 in the service environment, and supply the token to the local operator via secure out-of-band means. A digest alone is not proof of entropy; never configure a predictable token. The process must not bind publicly or sit behind a proxy.

```bash
cd backend
# In a private terminal: generates an ephemeral token once, prints token+digest.
python -c 'import secrets,hashlib; t=secrets.token_urlsafe(32); print("Credential:",t); print("SHA256:",hashlib.sha256(t.encode()).hexdigest())'
# Set the SHA256 (not the secret) and the required capacity attestation.
export ARCHITECT_LARGE_IFC_TOKEN_SHA256='<64 lowercase hex digest>'
export ARCHITECT_LARGE_IFC_DEDICATED_HOST='8GiB-2CPU-single-worker'
python -m uvicorn large_ifc_main:app --host 127.0.0.1 --port 8091 --workers 1 --no-proxy-headers --no-access-log
```

On the same host, run `python scripts/large_ifc_client.py model.ifc` or `python scripts/large_ifc_client.py baseline.ifc current.ifc` from repository root. Use `--confirm-common-coordinates` only after professional confirmation of common frame. The client prompts for the bearer without echo, sends no credential via command arguments, and prints JSON to stdout. Redirect stdout only to a file the operator intends to retain. Stop the service and unset the digest after the controlled session. Do not expose this as team identity, SSO, tenant separation, role delegation, TLS remote API, or internet authentication. A local machine user with the bearer can invoke it.

## Exactly framed protocol

POST raw `application/octet-stream`, fixed Content-Length, no compression, no multipart, no chunked Transfer-Encoding, no Origin/browser CORS, no query parameters. One bearer recognized by constant-time comparison against its configured digest, one loopback ASGI peer and server address, exactly one local Host (localhost, 127.0.0.1 or [::1], optional valid port), and no Forwarded, X-Forwarded-*, X-Real-IP or Via headers (Uvicorn command also disables forwarded headers), no route in normal API. Only canonical unpadded base64url strings encoding 32 bytes are accepted as bearers. These checks do not authorize use behind any proxy, including one that intentionally strips forwarding evidence. The request gate rejects a second authorized request immediately (429, Retry-After 10) and holds admission until worker thread finishes even if ASGI task cancelled. It returns disabled 404 and bad credential/origin/peer/host 403 before reading uploaded bytes, and insufficient visible runtime capacity 503 after authorization, before parsing the body.

| Route | Required headers | Body |
|--|--|--|
| `/api/v1/large-ifc/inspect` | X-IFC-Name, Content-Length | One IFC ≤96 MiB |
| `/api/v1/large-ifc/delta-preview` | X-Baseline-Name, X-Current-Name, X-Baseline-Length, X-Current-Length, X-Confirm-Common-Coordinates: true/false, Content-Length | Baseline bytes then current bytes. Each ≤96 MiB, total exactly their sum. |

Source filenames are simple ASCII IFC names. Every count is checked before reading; truncated, surplus or ambiguous body/header lengths as exposed by the HTTP/ASGI message framing fail closed. Bytes following Content-Length on an HTTP connection are interpreted by the HTTP server, not part of the current request body; this endpoint does not authenticate multiplexed connection contents as a whole. Under normal ASGI streaming the service keeps only the current source bytes, processes and hashes them, and drops them before reading the next source. It keeps metadata reports for comparison, never caches across requests or writes source files to disk; operating-system swap/core dump configuration remains the operator's duty. Network stack and individual ASGI messages can buffer additional bytes. The raw framing avoids multipart temporary files and constructing both full source byte objects in the service. The supplied client reads regular files in 1 MiB chunks, not one giant pair.

The dedicated worker runs with existing restricted environment/pipe transport; 3 GiB address-space limit, 30 CPU seconds, 45 wall seconds, 40 MiB IPC response cap. It rejects NUL, malformed STEP framing, >96 MiB, >12 million '#' reference markers (conservative lexical bound, not exact unique entity count), reuses the existing root/edge/fact/product bounds, and emits the same supported-product evidence using the exact shared register and comparator functions. 120s absolute body-read deadline includes time spent extracting baseline; final worker and report serialization follow. API output JSON capped at 64 MiB. No background queue, no jobs resumed after disconnect, no source retention, no OS sandbox claim. This is an evaluated synchronous operator path, not recommendation to raise reverse proxy or normal application's caps; actual proxy integration would require separate capacity/security review.

## Tests and scope

`cd backend && python -m pytest -q tests/test_large_ifc.py` checks exact legacy receipt equivalence on synthetic real IFC parser fixtures, strict malformed/cap/authorization rejections, no body read when disabled, exclusive streaming, cancellation admission, worker timeout/failure/recovery, output cap and capacity attestation. Normal routes remain untouched. Licensed BIM4LCA holdout script is opt-in, not in routine CI; it verifies published archive version/ranges, exact member CRC and SHA, emits aggregate counts/timing/RSS only and never writes source bytes/model records. Do not run network benchmark repeatedly or concurrently with heavy model work.

### Actual authorized large-model result (29 Dec 2026)

Two runs of the dedicated ASGI endpoint used exact Nordic Innovation BIM4LCA permit (82,294,444 B) and as-built (83,761,311 B) source members under CC BY-SA 4.0, original design team Huvila Oy/VTT/Gravicon/Granlund, [publisher files/license](https://www.nordicsustainableconstruction.com/knowledge/2024/august/bim4lca-files), documented in [official report](https://pub.norden.org/us2024-439/8-bim-models-supporting-the-bim-based-building-lca.html). They are example models, not construction deliverables. Two exact compressed member ranges only, not the complete archive; independently validated advertised version, CRC and source SHA. No source model or derived detailed register retained or redistributed.

| Result | Observed |
|--|--|
| HTTP status / compact JSON | 200 / 1,081,242 bytes in both runs |
| End-to-end including external network transfer | 52.64 s / 62.93 s |
| Supported products / typed length facts baseline and current | 1,002 / 1,006; 2,205 / 2,223 |
| Exact GUID matched changed / matched no detected changes | 322 / 678 |
| Only observed in current / baseline supported scope | 6 / 2 (not creation/deletion proof) |
| Changed facts / unresolved comparisons | 734 / 1,639 |
| Exact comparison receipt (both runs) | `52161fb88ede0a3c868a5ec4f09e64d98554753f547d5fa738e592974d20ce54` |
| Second run measured RSS, API+harness / worker / simultaneous sum | 360.7 / 981.4 / 1,198.6 MiB |
| Child processes | 2 distinct, max 1 simultaneous, 0 remaining; child `ru_maxrss` 980.8 MiB |

The second run tracked exact worker Popen PIDs and sampled /proc RSS every 50 ms, including benchmark/network client memory in the API process; first run's sandbox lacked /proc task children listing, so it was not a worker RSS measurement. Sampled RSS is not a worst-case guarantee or a cgroup peak; sum can double-count shared pages. Test ran against in-process ASGI, not a deployed socket/reverse proxy. Both runs retained their same exact expected source fingerprints and comparison receipt. These are narrow product metadata changes, **not geometry diff, clash, quantity/design validation or savings proof**. No coordinates compared (common frame not confirmed). No new large source download is necessary to exercise synthetic CI.

## Optional asynchronous in-memory metadata jobs

The synchronous operator service stays available with its original one-source-at-a-time streaming behavior. A second explicit capability enables asynchronous jobs **only in the already opted-in dedicated loopback service**:

```bash
# Same random bearer digest, dedicated 8GiB/2CPU/one-worker attestation and
# loopback/no-proxy/no-access-log command above. Also explicitly:
export ARCHITECT_LARGE_IFC_ASYNC_JOBS=true
```

Default unset/false leaves job routes unmounted. No normal API, Nginx/local pilot proxy, browser UI or public deployment route is added. The same local peer/server/Host/Origin/forwarding-header/token guard and visible capacity recheck apply to every job request. Job submission additionally rejects >64 headers or >16 KiB aggregate header bytes. Only use this service on the dedicated host; bearer holders have the same single operator authority, **not separate tenants/users**.

### Operator workflow

From repository root, the same local CLI prompts for the bearer with no echo and never accepts remote URLs or bearer command-line arguments:

```bash
python scripts/large_ifc_client.py --submit-job baseline.ifc current.ifc
# Prints the 202 receipt including job_id (or one source for register).
python scripts/large_ifc_client.py --job-status current
python scripts/large_ifc_client.py --job-status <job_id>
python scripts/large_ifc_client.py --job-result <job_id>
python scripts/large_ifc_client.py --cancel-job <job_id>
```

Optionally redirect a successful result to a file you specifically intend to save. The CLI computes SHA-256 by streaming each file before re-reading it to upload; a changed source fails verification. No source or result file is automatically created. The service requires complete, exact raw body framing **before** returning 202, then continues in-process even if the submitting connection disappears. A lost 202 can be recovered via authenticated current status. Disconnect during upload does not create a job.

| Dedicated endpoint | Contract |
|--|--|
| POST `/api/v1/large-ifc/jobs/inspect` | Same exact raw framing as synchronous inspect, plus required lowercase `X-IFC-SHA256` |
| POST `/api/v1/large-ifc/jobs/delta-preview` | Same exact pair framing, plus required lowercase `X-Baseline-SHA256` and `X-Current-SHA256` |
| GET `/api/v1/large-ifc/jobs/current` | Recover only current job's opaque ID/status/verified source metadata |
| GET `/api/v1/large-ifc/jobs/{job_id}` | Authenticated status, stage, verified source names/byte lengths/SHA, expiry and result availability |
| GET `/api/v1/large-ifc/jobs/{job_id}/result` | Exact JSON only on success, otherwise 409 or unknown/expired 404 |
| DELETE `/api/v1/large-ifc/jobs/{job_id}` | 202 cancellation requested while active; 204 removes terminal receipt/result immediately |

POST returns 202 with a random 192-bit opaque ID, Location and Retry-After 2. Status values: accepted, running, cancelling, succeeded, failed, cancelled, timed_out. One shared execution permit covers sync and async, including upload and cleanup; concurrent submission/inspection gets 429 before reading body. No pending queue, automatic retry or multiworker/replica support. Exactly one terminal receipt/result is kept for at most 10 minutes after completion, with a timer and read-time check. A successfully accepted new job replaces the preceding terminal result; a rejected or incomplete new upload does not. Fetch/export first if it is needed. One shared permit covers result downloads as well as sync or async work (otherwise 429), 30s bounded send for both dedicated sync responses and job results, result max 64 MiB immutable JSON, no-cache responses. Expiry/delete can remove the stored receipt during an authorized download, but cannot admit new work until that old response exits. One retained terminal job result is allowed; a synchronous request can still run with a previously retained terminal job result (bounded response plus at most one stored job result). Status/result/delete reject any declared body or compression/transfer encoding.

### Resource and cancellation boundaries

Unlike the synchronous path, an asynchronous pair accepts both sources before extraction, so up to **192 MiB immutable source bytes** (96 MiB each) can remain in memory until consumed; temporarily copying one input from the framing bytearray into immutable bytes adds up to another 96 MiB, plus ASGI/network buffering. No source staging, disk persistence, database or durable queue. Sequential worker processing pops the first immutable source and drops it when extraction returns; only metadata reports remain for the comparison. All source references are released on failure, cancel, timeout or completion. Source chunks and reports are still subject to existing IFC worker RAM/CPU/wall/output and semantic limits. Avoid OS swap/core dumps via operator configuration: Python memory release is not cryptographic erasure.

A 120s job deadline starts **after acceptance**, separate from the bounded 120s upload deadline. Explicit cancel, job deadline, capacity loss detected at a request/stage or by the one-second autonomous capacity watchdog during an active job, and graceful lifespan shutdown set a cancellation event. The watchdog is best-effort event-loop timing, not a hard real-time resource quota. The native pipe transport checks it at ≤100ms intervals (including child exit wait), kills the worker process group, and reaps the child before releasing the permit; the second source is not started after cancellation. Python comparison checks cancellation between rows and before/after its digest; serialization/hashing of already bounded metadata cannot be forcibly preempted mid-call. During such a call, status stays cancelling and the permit remains held until actual thread completion; no partial result can be published. The deadline is a cancellation request, **not an instant hard-stop SLA** for the finite Python phases. Worker 45s wall limit still applies independently. Graceful service shutdown cancels/reaps and forgets the job even if its lifespan waiter is cancelled. A task cancelled before its coroutine starts is cleaned by its completion callback exactly once. **Process restart loses all job and result state**; no durable recovery or cross-process retrieval. The dedicated Linux worker requires a parent PID and PR_SET_PDEATHSIG(SIGKILL) guard before parsing, checks parent identity again after arming it, and fails closed if the guard is unavailable. In a forced crash/SIGKILL, process death signaling supplements but cannot replace OS/init orphan reaping; stop the dedicated process/container and verify cleanup. This is not an OS sandbox or recovery guarantee.

### Synthetic upload benchmark, not production capacity

`python scripts/benchmark_large_ifc_jobs.py --mode sync` and `--mode async` ran independently with the same synthetic IFC4 pair padded to 80/84 MiB to exercise full raw input size. Actual parser workers and exact comparison executed, no network/source files/socket listeners. Both modes returned the identical 5,622-byte response (SHA-256 `b37eaed68710aa8525918847097e1241468dc58c5cdf553a4482d6f6a6f85fb3`, receipt `a08e2b9cac85c39797ddaabc77f7489bbd010c8f14cf0a8e3e7234188786d405`). Exact Popen child PID RSS sampled every 20ms; peaks include benchmark/ASGI overhead.

| Measured | Synchronous | Asynchronous |
|--|--:|--:|
| Host response / 202 acknowledgment | 6.410s | 0.344s |
| Complete exact result | 6.410s | 4.981s |
| Parent RSS peak | 342.4 MiB | 426.5 MiB |
| Sampled simultaneous total RSS peak | 806.0 MiB | 864.0 MiB |
| Sequential children / unreaped | 2 / 0 | 2 / 0 |

The async mode traded ~84 MiB additional peak parent RSS for an immediate receipt after uploaded SHA verification; single-run timing variation is **not throughput acceleration**. Padded synthetic IFCs have minimal product complexity and do not reproduce the actual licensed large-pair memory profile above. The earlier real-model synchronous benchmark remains a separate 1.17 GiB measured total, not a validated asynchronous worst-case. Keep the 8GiB/2CPU/single-instance dedicated configuration. No production deployment or repeat external model download was performed for async.

Run focused checks: `cd backend && python -m pytest -q tests/test_large_ifc_jobs.py tests/test_large_ifc.py tests/test_ifc_runtime.py`.


### Independent async reliability QA (synthetic, no new source download)

Focused suite `tests/test_large_ifc_jobs.py tests/test_large_ifc.py tests/test_ifc_runtime.py`:
56 tests passed. Actual >17 MiB dedicated worker was spawned, cancellation
requested while it awaited input, admission remained occupied until kill/reap,
then a second exact source successfully produced its SHA-linked register;
both Popen children reaped, working directory remained empty. Separate Linux
subreaper harness killed the supervising process while its worker's input
writer remained open, observed SIGKILL from parent death and reaped the orphan.
Synthetic blocked compare/serialization and cancelled lifespan waiter retained
admission and exposed no partial result. Before-first-task cancellation
released exactly one permit and cleared sources. A no-poll capacity drop
triggered the watchdog; invalid/repeated/truncated/disconnected/slow uploads
did not replace an existing terminal result, and a stalled deleted result or
synchronous response prevented new admission until the transfer exited. No
ordinary API routes, proxy configuration, production deploy, or new external
IFC download changed. No claim of cross-user access isolation, durable queue,
hard real-time SLA or memory erasure.
