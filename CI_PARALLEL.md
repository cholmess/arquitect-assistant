# Parallel exact-head verification

The single `Verify product / backend, frontend and browser` check still gates the entire current event commit. Full backend tests and full frontend tests/build run concurrently. The latter builds the default SPA **once**, then four independent browser shards consume one integrity-checked build. A final job keeps the existing required check name and fails unless every preceding check (including every matrix shard) succeeds. No `pull_request_target`, skipped validation, `continue-on-error`, write token, deploy or publish job. All checkouts explicitly use `${{ github.sha }}`: for `pull_request` this is the same synthetic merge commit normally tested by default checkout, not an unverified branch alias; for `push` it is the exact new commit. Merge automation must still check the relevant exact PR head/merge evidence before merging.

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
