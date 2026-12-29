# Local-only native Office/IFC pilot package

**No production deployment, public binding, remote workspace storage, or customer-source persistence.** This package wraps the PR25/native-template application snapshot (`f6bb4d3`) in an optional local Docker Compose pilot. It does not change the application API, frontend or current document/geometry semantics. Use synthetic/authorized project examples only. The application remains an unauthenticated local tool: anyone able to access the same local host/service can use it. It is not a hardened public SaaS, enterprise IAM, or certified engineering approval.

## Requirements and build lock

- Docker Engine/Desktop with the Compose v2 CLI and Linux `amd64` containers. The current exact Python/Node runtime used to prepare the lock is Python 3.12.16 and Node 24.24.0. Linux amd64 is explicit because the native IFC and scientific-library dependency closure was verified in that environment; ARM emulation may be substantially slower and was not tested.
- Reserve **at least 8 GiB for the API container and two CPU cores**, plus 512 MiB for the static proxy and host/VM overhead (a host/VM with at least 10–12 GiB available and ≥3 cores is preferable). This is a provisional pilot envelope, not a capacity SLA. A smaller host should retain the default one document/one IFC kernel and divide heavy model scope; reduced memory/CPU throughput was not measured.
- Python direct requirements in `backend/requirements.txt` are unchanged. `deploy/pilot/python-requirements.lock` contains 59 exact direct/transitive package versions from the tested environment. The image installs only these versions (`--no-deps --only-binary=:all:`), runs `pip check` and checks native imports. Regenerate only from a vetted environment with `python scripts/generate_pilot_python_lock.py > deploy/pilot/python-requirements.lock`, review the diff and rerun tests. Node uses the existing lockfile and `npm ci` (not a floating `npm install`); the optimized build disables source maps and inline runtime scripts for the proxy CSP. Base-image patch tags (`python:3.12.16-slim-bookworm`, `node:24.24.0-bookworm-slim`, `nginx:1.28.0-alpine`) are explicit and overrideable as reviewed build arguments. This is dependency-version reproducibility, **not a cryptographically pinned bit-for-bit build**: registry tag availability/digests and OS apt packages remain unverified in this environment. Verify image tags, pin approved immutable digests, recreate a tested wheel/artifact mirror and run supply-chain/image CVE review before any wider rollout. Spanish Tesseract (`spa`), `eng`, and standard fonts are installed and the Spanish language package is checked at image build.
- Building can download base images, packages and dependencies if not cached; execution is intended only on the trusted local machine. Do not copy real customer documents, credentials, personal `.env`, or database files into the repository source/public directories. `.dockerignore` uses a narrow allowlist, copying only code, committed public synthetic assets and packaging files; no repository history, examples outside the bundled demo, tests, host dependency trees, or `.env`.

## Local operator commands (do not run on a public server)

The manifest is JSON (valid Compose configuration), deliberately not combined with a production deployment file. Check first:

```bash
python scripts/check_pilot_packaging.py
docker compose -f compose.pilot.json config --quiet
docker compose -f compose.pilot.json build
```

Start explicitly only on your local computer after review:

```bash
# Safe defaults: one admitted document request, one native IFC kernel.
docker compose -f compose.pilot.json up
# Open http://127.0.0.1:8080 in your local browser, not a public tunnel.
```

Only **127.0.0.1:8080** is published on the host. The API's port 8000 is not published; it joins only the internal backend network. The web proxy joins that network plus a dedicated non-internal bridge for host loopback publication, with the bridge default binding also fixed to 127.0.0.1. Docker internal-only networks lack a host route, which can prevent an otherwise healthy container from accepting published loopback connections. [Docker Compose network guidance](https://docs.docker.com/compose/how-tos/networking/) explains this topology. The web container may have outbound network connectivity on the ingress bridge; it has no dynamic upstream (the proxy targets only the internal API), but this is not an egress-denial guarantee. The API remains on the internal network only. No `0.0.0.0` host port, public domain, reverse tunnel, forwarded IDE port, or externally reachable deployment is configured. Check your Docker/VM/network platform actually honors loopback-only publication; if the dedicated bridge cannot expose a host-local port on your platform, stop and report it rather than relaxing binding. Use Docker Engine 28+; [Docker port publishing guidance](https://docs.docker.com/engine/network/port-publishing/) notes that older releases could expose localhost-published ports to same-L2 peers. Never attach another service to the ingress bridge or enable direct routing. Do not share this unauthenticated pilot outside a trusted local machine.

The supportable heavier pilot configuration requires provisioned resources and explicit overrides:

```bash
ARCHITECT_MAX_DOCUMENT_REQUESTS=2 ARCHITECT_IFC_MAX_KERNELS=2 \
ARCHITECT_API_MEMORY=8g ARCHITECT_API_CPUS=2.0 \
  docker compose -f compose.pilot.json up
```

The entrypoint refuses malformed slot values, document slots exceeding IFC slots, two slots without detected ≥8 GiB / ≥2 CPU, or any enabled/credential-configured server workspace. A 2/2 configuration admits two light operations or **one exclusive heavy** IFC/native reissue, not two heavy operations. The earlier measured 13 MB architecture + 6.8 MB electrical synthetic/public-licensed clinic full plan fixture took ~81–98s, and its slower native stage approached the 90s ceiling under shared host load. Do not extrapolate a real-project rate or SLA from that one fixture. See `CONCURRENCY_BENCHMARK.md`.

## Resource and request boundaries

| Layer | Local pilot settings |
|---|---|
| API process | UID/GID 10001, read-only root, one Uvicorn worker, max 8 concurrent ASGI connections/tasks, process-local weighted document admission, 5s keep-alive, 15s graceful shutdown. No access logs or trusted forwarded headers. |
| API container | 8 GiB default memory limit and equal memory+swap cap; 2.0 CPU quota; 128 PIDs; bounded noexec/nosuid/nodev `/tmp` tmpfs 512 MiB, no persistent volumes, no core dumps; nonroot with all Linux capabilities dropped and no-new-privileges. |
| Web proxy | Nonroot UID/GID 10001, one Nginx worker, 128 worker connections, 12 simultaneous connections per address (429), 512 MiB memory / 0.5 CPU / 64 PIDs, read-only root and bounded ephemeral `/tmp` 256 MiB, no persistent access/request logs. |
| Network | API internal-only network; web joins internal network and dedicated ingress bridge with loopback-default binding; fixed same-origin proxy and explicit 127.0.0.1:8080 host publish only. Block nonlocal Host, cross-origin Origin or Sec-Fetch-Site; strip legacy permissive CORS, Authorization and Cookie on upstream requests, and Set-Cookie/CORS responses. Optional server workspace endpoints explicitly 404 at proxy and remain disabled in API. |
| Ingress | Proxy per-route body ceilings exactly mirror current API `ROUTE_LIMITS` (19 entries); native reissue preview/export 192 MiB incl entire multipart wrapper, inspect 52 MiB, generate/hybrid 84 MiB, project reissue 84 MiB, issue assembly 100 MiB, and others 14–72 MiB. Fallback API 100 MiB. API still enforces per-file/count/manifest and streaming aggregate validation; proxy guards do not grant larger file limits. Static SPA requests limited to lightweight GET/HEAD. |
| Time and buffers | 10s header receive inactivity, 60s body receive inactivity, 5s upstream connect, 120s upstream send inactivity, **600s upstream read inactivity** for long native jobs, 60s response send inactivity. Request buffering disabled with HTTP/1.1 upstream; response buffering/cache and proxy retry disabled. Existing IFC/CAD/PDF/OCR native worker wall/CPU/address-space limits remain independent. |

These are cgroup/container configuration bounds, not proof the engine enforces them on your particular host. Check runtime inspection and actual pilot behavior before trying large models. Native RLIMIT_AS ceilings (e.g., two IFC workers at up to 3 GiB each) are *address space*, not actual reserved RSS; temporary data, decoded ZIP/XML, render objects and web process also consume memory. API tmpfs counts toward the container budget and can reject processing when full. Proxy timeouts are inactivity deadlines, **not absolute end-to-end job cancellation**; an upstream process can continue briefly after client disconnect/timeout. Weighted admission returns 429 before parsing the rejected upload; Uvicorn or proxy outer caps can return 503/429 earlier under bigger bursts. There is no tenant quota, durable shared queue, production ingress authentication, aggregate multi-worker resource reservation or guaranteed throughput. Read-only mounts, nonroot/capability drop, no-new-privileges and internal-only API network improve the local boundary; they are **not a validated OS sandbox for arbitrary native parser inputs**. Do not weaken file/resource/engineering validation to increase capacity.

## Data lifecycle and optional workspace storage

The API receives source bytes to process requests; Starlette multipart and OCR/CAD scratch may use **ephemeral bounded tmpfs**, and process memory holds input/output while executing. No source volume, external storage, database file on host, credential file, `.env` or customer artifact directory is mounted. Container logging driver `none` disables retained request/error logs by default; API access logs and proxy access logs are off. Build logs and engine health state are separate. Browser local workspace can keep **metadata** in its local storage per existing local-first settings; user may explicitly export/download outputs to local disk. Synthetic demo files in the image are intentionally public example assets, not customer documents. No server-side workspace sync is available in this HTTP local pilot, even if a later app revision adds the optional component/router; API startup enforces `false`, and proxy denies its routes. TLS-only remote workspace opt-in must be reviewed/configured separately, never by overriding this pilot.

Stopping/removing containers discards their tmpfs scratch; this is not cryptographic erasure or an encrypted-at-rest guarantee. Engine/host memory/swap/crash artifacts and downloaded files have separate lifecycle. Do not use this packaging for regulated/sensitive customer files without an appropriate deployment and privacy/security review.

## Verify the local running package and stop

Once running, from the host (fixed loopback only):

```bash
docker compose -f compose.pilot.json ps
docker compose -f compose.pilot.json port web 8080
# Must be 127.0.0.1:8080; `port api 8000` must show no published port.
docker compose -f compose.pilot.json port api 8000
curl --fail http://127.0.0.1:8080/health
# In your tested local Python environment with httpx installed:
python scripts/smoke_pilot_packaging.py --compose
# Stop when done; no service is set to restart automatically.
docker compose -f compose.pilot.json down
```

The smoke never starts a server. `--compose` explicitly checks the fixed loopback URL, same-origin SPA/deep links, Host and cross-origin blocking, no permissive upstream CORS, early one-byte-over-cap rejection for eight mounted routes (192/56/20/5/2 MiB; headers only, no large-body transfer), V1/V2 private workspace and dedicated large IFC namespaces disabled, and an actual synthetic CSV/XLSX/DOCX/DXF closure plus exact output hashes. The expanded smoke reuses the real exported ZIP to create/apply a four-role profile without approval inheritance, derives/replays six literal CSV cells with exact source/derivative and proof hashes (a valid 2 MiB proof forces aggregate upload above the 2 MiB triage ceiling, exercising the 5 MiB replay override), and verifies/replays the strict PDF/DXF gate using the exact bundled originals and returned receipt bytes. Proxy-mode checks include no-store, no external redirects/CORS, and spoofed forwarding headers; the static checker and isolated container network policy establish the fixed private upstream and credential/forwarded-header stripping. The in-process smoke does not prove Nginx runtime behavior. Never supply another host or public URL. Default script mode uses in-process ASGI (no socket): `python scripts/smoke_pilot_packaging.py --check-build` after a local build. For the API process health/slot check without binding: `ARCHITECT_WORKSPACE_SERVER_ENABLED=false PYTHONPATH=backend python deploy/pilot/api_entrypoint.py --check`. Static packaging drift test: `cd backend && python -m pytest -q tests/test_pilot_packaging.py tests/test_upload_admission.py`.

## Verification performed for this increment

- Python lock generated from installed verified environment; `python -m pip check` clean. Static packaging checker with `--check-installed` verified 59 pins, NPM lock, 19 cap entries and secure defaults.
- 24 backend packing/admission tests passed; startup `--check` with 1/1 and 2/2 passed without binding. Actual optimized frontend build from exact native branch with equivalent build flags succeeded using the existing local dependency tree (not a fresh container `npm ci`). Built index contains one external script, no inline scripts/source maps, all five synthetic demo assets byte-identical.
- In-process ASGI smoke passed: health 200, optional workspace 404, over-cap native declared upload 413, four CSV/XLSX/DOCX/DXF synthetic artifact outputs verified with exact receipt hashes and all proposed changes closed. No external traffic or host service started.
- **Docker/Compose/Nginx binaries and Docker socket were unavailable here.** Did not escalate privileges, pull images, run containers or bind ports. Static Compose JSON/Nginx configuration checks are not engine syntax validation nor evidence of actual network isolation, TLS, CSP behavior, or enforced resource limits. Operator must run `docker compose config`, exact image build, and `--compose` smoke locally before considering the package runnable. No deployment/public exposure was attempted.

CI provides an isolated container build/smoke workflow on packaging changes, or by manual workflow dispatch. It builds locally on the hosted test runner, starts only the loopback Compose profile with conservative 1/1 slots and synthetic inputs, checks actual network membership and published ports, waits up to 20 seconds for host loopback HTTP health, then checks the actual proxy and removes containers. The first hosted test built both images and reached healthy containers but failed host loopback connectivity with the original internal-only network; the revised ingress topology must pass the same complete test. Failure diagnostics print only service/port/network metadata, not source or environment contents. It never publishes images or deploys to a customer environment. The corrected profile passed hosted container workflows 52567274735 and 52567361297, including actual host-loopback connection, proxy guard and four-format operation. This is ephemeral test-runner validation, not production deployment or support on every Docker host. In-process ASGI checks alone do not validate container/proxy behavior.
