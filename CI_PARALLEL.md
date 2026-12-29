# Parallel exact-head verification

The single `Verify product / backend, frontend and browser` check still gates the entire current event commit. Full backend tests and full frontend tests/build run concurrently. The latter builds the default SPA **once**, then five independent browser shards consume one integrity-checked build. A final job keeps the existing required check name and fails unless every preceding check (including every matrix shard) succeeds. No `pull_request_target`, skipped validation, `continue-on-error`, write token, deploy or publish job. All checkouts explicitly use `${{ github.sha }}`: for `pull_request` this is the same synthetic merge commit normally tested by default checkout, not an unverified branch alias; for `push` it is the exact new commit. Merge automation must still check the relevant exact PR head/merge evidence before merging.

## Bounded V2 HTTPS dependency outlier

On [PR56 attempt 1, job 162782921571](https://github.com/cholmess/arquitect-assistant/actions/runs/52605753087/job/162782921571),
the required V2 HTTPS job entered Playwright's system-package install at
20:20:48 UTC. The runner's Azure Ubuntu mirror failed to return InRelease,
then its configured official archive fallback obtained signed InRelease at
20:21:06. The next log was cancellation at 20:35:30. No browser/security
test ran, so the aggregate correctly failed. Another browser shard on
the same run fetched 22.7 MB of Playwright system dependencies in 4m16s,
then completed green, illustrating download variability rather than a code failure.

Reserve 20 minutes for the complete required V2 job, matching the
existing browser-job outer bound, with an explicit **15-minute
dependency step timeout** so an install cannot consume the new budget.
A late successful install leaves time for the unmodified build and both
HTTPS security smokes. An actually stalled install still fails; no
automatic retry or successful bypass. Existing operation/browser test
timeouts, signed configured apt sources, dependencies, exact optional SPA
and required aggregate remain unchanged. This is resilience to late
success, not a faster mirror or a guarantee against the observed stall.

The official [GitHub Actions step/job timeout syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)
supports both bounds. Ubuntu Noble's [HTTP acquire timeout](https://manpages.ubuntu.com/manpages/noble/man1/apt-transport-http.1.html),
[HTTPS acquire options](https://manpages.ubuntu.com/manpages/noble/man1/apt-transport-https.1.html)
and [APT retries](https://manpages.ubuntu.com/manpages/noble/man5/apt.conf.5.html)
document connection/data inactivity and repeated failed-file acquisition,
not a complete step wall deadline. The runner already performed fallback;
its effective defaults and exact reason for the subsequent index stall
are unproven. Do not alter timeout/retry settings or trust roots, disable
signature validation, bypass an apt update, substitute a mirror or
introduce a cross-run executable cache based on this evidence.

## Same-run V1/V2 system-dependency co-location (prototype)

PR58's [exact run 52611649466](https://github.com/cholmess/arquitect-assistant/actions/runs/52611649466)
ultimately succeeded, but its V2 job spent 3m42s downloading the 14.9 MB
Ubuntu index, then 1m19s for 22.7 MB of Playwright system packages;
the contemporaneous V1 runner fetched these in ~1s/0s. V1 completed in
approximately 94s, V2 in 419s. On PR55 the same separate HTTPS jobs
completed in 118s/106s. The last normal browser in PR58 completed about
271s after the run started (backend shards ~229s/233s); PR55 backend B
took 315s. A co-located healthy HTTPS path using the same two clean builds,
four smoke invocations and independent package/browser installations but
one instead of two signed system-package installs is estimated at
~200–215s plus a short required sentinel. This is an estimate, not an
observed hosted speedup; the normal path has margin on those runs. A
slow shared runner still delays both modes and can fail the bounded job.
This reduces one system-mirror exposure, not the impact of a bad mirror
in other required jobs (and not all dependency downloads).

The original `optional workspace HTTPS security smoke` job now checks out
the event SHA at two distinct paths, `workspace-v1` and `workspace-v2`.
Each builds its own checkout with the opposite, explicit opt-in flags,
fresh `npm ci` and separate same-run npm cache, Python virtualenv with
no pip cache, Playwright browser install/directory, and private temporary
directory. Only signed runner OS packages from the first unchanged
`playwright install --with-deps chromium` are shared. The second mode
downloads its own pinned Chromium without repeating that system package
step. Each script generates its own temporary test certs/bearer/private DB,
creates fresh browser contexts, and closes them. No source/build,
credential/DB/browser storage, executable artifact or cross-run cache is
transferred between modes. Check exact Git identity and clean tracked/
untracked status before each mode's setup and again after all four
mandatory smoke steps. No default build artifact or job is altered.
The same untrusted PR could still alter code/tests; these checks provide
source/workflow consistency, not defense against malicious reviewed code.

The combined runner produces a same-run event-SHA and four-mode output
only after the **actual outcome** of every individual V1 HTTPS, V1-opted-in
V2 adversarial, V2 HTTPS, and V2 principal HTTPS smoke is success. The
original separate `optional V2 workspace HTTPS security smoke` check
name remains as a required lightweight sentinel. It requires combined
success, exact event SHA and all four mode names; missing or skipped/
cancelled/failed outcomes do not produce proof. Existing aggregate job
and both result requirements remain unchanged. There is no additional
runner count and no rerun/skip fallback. The combined job retains a
20-minute outer limit and 15-minute dependency-step ceilings.

Static mutation tests reject deleting/skipping a required smoke,
wrong workspace/feature flags, a shared browser directory, repeated
privileged apt install, removing a proof condition, or removing the
sentinel exact-head check. Executable shell negative tests ensure failed,
skipped or cancelled outcomes cannot write proof and that wrong/missing
SHA/result/modes cannot pass the sentinel. Hosted confirmation of the
new same-run arrangement is still required before claiming benefit.

## Job groups

| Job | Coverage |
|---|---|
| Backend | Existing full `python -m pytest -q`, pinned Python 3.12 setup, Spanish/English OCR installation, backend `pip check`. |
| Frontend | Existing `npm ci`, full `npm test -- --watchAll=false --runInBand`, default `npm run build` with `CI=true`, explicitly `REACT_APP_ENABLE_SERVER_WORKSPACE=false`. One build artifact uploaded. |
| Browser `coordination-ifc` | `smoke_coordination.py`, `smoke_ifc_products.py`, `smoke_ifc_product_delta.py`, `smoke_ifc_closure_verification.py`. |
| Browser `release-cad` | `smoke_release_ledger.py` with original `LEDGER_NATIVE=1`, `LEDGER_GATE_BROWSER=1`, then `smoke_original_source_analysis.py` and `smoke_receipt_inspector.py`. Original CAD smoke now receives the installed Playwright browser path explicitly instead of depending on incidental `/usr/bin/chromium`. |
| Browser `workspace` | `smoke_project_review.py`, `smoke_project_workspace.py`, `smoke_example_onboarding.py`, `smoke_contract_milestones.py`. |
| Browser `native-office` | `smoke_native_office_reissue.py`. |
| Optional server HTTPS | Existing `smoke_server_workspace_https.py` independently builds the explicitly opted-in SPA with generated temporary test credentials. No artifact upload. |

Every existing smoke on the reviewed base remains included exactly once. Browser matrix `fail-fast: false`, maximum four concurrent shards; each has the same backend requirements, OCR dependencies and pinned Playwright installation, `pip check` before/after smoke dependencies. No dependency or `node_modules` caches introduced in this increment: repeated downloads/installations cost runner time, but we avoid a new cross-run trust surface while measuring the impact. Later caching of only package-manager downloads with lock-scoped keys and integrity checks can be evaluated separately; never cache generated builds, customer artifacts, virtualenv executables or secrets across untrusted PRs. Newly added smokes must be appended to the appropriate shard and coverage regression; never silently skip a missing script.

## Same-run artifact handoff (not a signed production build)

`ci_frontend_artifact.py` packs only regular safe-path files from `frontend/build`, bounds member count, actual size and manifest, binds the exact event Git SHA and package-lock SHA, records every member's SHA-256/length and outputs the archive's own SHA-256 to a job output. Upload uses one ZIP, no additional compression, immutable per-run/attempt name, retention 1 day and error if absent. Browser shards require a numeric artifact ID plus expected digest, download **that exact ID from the current workflow run** with no cross-run token, verify archive SHA before decode, identical checkout/lock and exact member bytes, refuse symlinks/unsafe paths/duplicates/extra files, then restore a fresh `frontend/build` via manual validated staging. No tar/ZIP `extractall`, no copying arbitrary artifacts into the checkout, no fallback to other runs. The artifact contains compiled public code and repository synthetic demo assets only; never include real files, credentials, logs, backups or opted-in workspace data.

Same-run integrity is not attestation of code trust. A PR's workflow/code remains untrusted and can change what it builds; these jobs have read-only repository token, no persisted Git credentials, no environment secrets, no privileged deployment consumers, and fresh hosted runners. A digest mismatch must fail the job, not be ignored as a warning. The explicit archive/member check is independent of GitHub's transport digest. The optional HTTPS workspace build is a **separate** job with `REACT_APP_ENABLE_SERVER_WORKSPACE=true`, generated temporary test credentials and no upload/export/reuse of that build as default demo. It is a required aggregate dependency, not a conditional missing-script skip.

## Official action sources and limits

All `uses:` references are full commit SHAs. The existing checkout and setup-node pins remain unchanged. The previous setup-python identifier was a 39-character abbreviated ref; use the verified full v5.6.0 commit with the same Python version input. Official release/commit/action definitions:

- [actions/checkout existing v4 commit](https://github.com/actions/checkout/commit/11d5960a326750d5838078e36cf38b85af677262)
- [actions/setup-python v5.6.0 commit](https://github.com/actions/setup-python/commit/a26af69be951a213d495a4c3e4e4022e16d87065)
- [actions/setup-node existing v4 commit](https://github.com/actions/setup-node/commit/49933ea5288caeca8642d1e84afbd3f7d6820020)
- [actions/upload-artifact v4.6.2 release](https://github.com/actions/upload-artifact/releases/tag/v4.6.2) and [pinned action inputs/output](https://github.com/actions/upload-artifact/blob/ea165f8d65b6e75b540449e92b4886f43607fa02/action.yml)
- [actions/download-artifact v4.3.0 release](https://github.com/actions/download-artifact/releases/tag/v4.3.0) and [pinned artifact-ID/same-run inputs](https://github.com/actions/download-artifact/blob/d3f86a106a0bac45b974a628896c90dbdf5c8093/action.yml)
- [GitHub artifact sharing and integrity](https://docs.github.com/en/actions/tutorials/store-and-share-data), [workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax), [GitHub Actions limits](https://docs.github.com/en/actions/reference/limits), [standard hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners), [public repository billing](https://docs.github.com/en/actions/concepts/billing-and-usage).

Standard GitHub-hosted public repository runner time is free under current GitHub policy, but jobs still use shared runner concurrency/rate limits and artifact storage/retention. The documented Free standard-runner concurrency is 20, shared with the account's other work; other plans and changing policies differ. Multiple active PRs can queue. Do not increase matrix shards blindly, circumvent limits or assume priority/instant capacity. Parallelization reduces critical path at the cost of repeated setup/runner minutes.

## Measured sequential baseline and estimate, not measured hosted parallel result

[PR25 successful CI job 162628196266](https://github.com/cholmess/arquitect-assistant/actions/runs/52561085482/job/162628196266), step-start log timestamps, gave approximately:

| Step | Seconds |
|---|---:|
| Backend/OCR prerequisites | 42.8 |
| Backend full tests | 226.8 |
| npm ci | 23.7 |
| Frontend full tests/build | 99.8 |
| Browser prerequisites | 24.2 |
| Coordination smoke | 66.6 |
| Native release ledger | 7.9 |
| IFC register | 6.5 |
| IFC product delta | 8.4 |
| Project review + local workspace | 11.9 |
| Original-source CAD | 26.4 |
| Native office reissue | 26.2 |

Total sequential job ~9m35 including setup/cleanup. Estimate from those timings: independent backend critical path ~4m35; frontend path ~2m04 + browser setup ~1m07 + longest default shard ~1m25 plus small artifact transfer/integrity overhead, ~5m before newly added tests. Therefore <6–8 minutes actual run time is a reasonable target, not a guarantee or a measured new CI duration. Queue waits, hosted runner variability, new smokes/dependencies and an independent HTTPS smoke can extend the wall. First actual exact-head parallel CI must be measured before claiming any improvement. Preserve full coverage even if the target is not reached.

## Local validation

`cd backend && python -m pytest -q tests/test_ci_frontend_artifact.py` checks artifact exact byte round-trip, wrong checkout/lock/digest, hidden/symlink files, unsafe extra/traversal member, mutated member hash, and static required-suite/aggregate/pin contract. The actual default frontend on reviewed base a4d47d0 built successfully using the existing tested dependency tree, packed to a ~1.4 MiB ZIP, verified/restored into a fresh exact-head clone (25 files), identical index and verified all member hashes. The actual IFC-product Chromium smoke passed on the freshly restored build using the available local browser executable. No GitHub workflow was triggered or deployed from this increment; exact hosted artifact action behavior remains to be verified by normal PR CI.


## Late backend-only balance (two existing runners, no coverage change)

Actual hosted log measurements, not assumptions about test counts:

| Run | A pytest | B pytest | A/B install | Last normal browser finish |
|---|---:|---:|---:|---|
| [PR55, 52604427614](https://github.com/cholmess/arquitect-assistant/actions/runs/52604427614) | 287 / 136.33s | 958 / 272.51s | 38s / 38s | release-cad 20:17:01 UTC |
| [PR56, 52605753087](https://github.com/cholmess/arquitect-assistant/actions/runs/52605753087) | 287 / 131.55s | 974 / 204.26s | 45s / 31s | native-office 20:25:14 UTC; coordination-ifc delayed by dependency download, finished 20:27:57 |

PR55 B finished at 20:18:12, 71s behind the last browser. PR56 B
finished 20:24:17; browser dependencies, not backend tests, drove the
later critical path. On PR56 coordination-ifc Playwright/Ubuntu apt
system packages fetched 22.7 MB in 4m16s (88.6 kB/s), while the apt index
and OCR downloads were normal. This is the same intermittent mirror
class observed earlier; reordering tests cannot fix it. No new caches,
mirror, package/version changes, skipped checks or other runners.

Move whole `test_native_reissue.py` and `test_specialty_candidate_bridge.py`
from B to A. Both runs' logged slowest durations include the same five
native reissue calls and three candidate-bridge calls; the visible hosted
lower bounds are 35.73s and 27.50s combined. On the cumulative local base
6d388b6, all 8 native and 19 specialty tests passed with module sums
35.34s and 50.37s; the same recorded slowest calls give per-module
host/local ratios estimating roughly 60s transfer on PR55 and 46s on
PR56. This is an estimate, not measured hosted improvement; it would
have plausibly reduced PR55's backend-critical path by around one minute,
not the PR56 mirror outlier. The two modules and two other alternatives
were actually run locally: 32 tests passed. All other module assignments,
default exact source/build artifact and required optional HTTPS/browser
coverage stay unchanged. The full collection remains 1,396 unique IDs
on this base; the 27 moved IDs make 349/1,047 instead of 322/1,074.
Both shard programs still collect all IDs, use the same sorted digest,
require exactly one passing call per selected test, and require equal
full-collection proofs in the aggregate gate. Hosted verification
remains required before claiming realized improvement.
