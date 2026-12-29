# CI critical path review
Observed GitHub Actions PR runs 35–37 (2026-12-29 UTC, before the V2 matrix). Times below are rounded seconds from raw job-log first/last timestamps and step-start transitions, not estimates. The required aggregate job is only evaluated after all jobs succeed.

| PR / workflow run | Backend total (pytest) | Frontend total (Jest; production build) | Coordination/IFC browser | Workspace browser | HTTPS opt-in |
|---|---:|---:|---:|---:|---:|
| 35 / 52570838474 | 285 (246) | 140 (98; 17) | 153 | 588 | 109 |
| 36 / 52574009995 | 318 (279) | 126 (87; 15) | 166 | 89 | 101 |
| 37 / 52575141777 | 198 (173) | 90 (61; 12) | 163 | 89 | 102 |

Apt/pip install and browser dependency/download steps are included in browser totals. In the atypical PR35 workspace job (162663775249), those two steps took respectively 288 and 269 seconds; only 26 seconds were spent in the actual workspace smoke. The logs show the Ubuntu mirror fetching OCR packages slowly. Normal coordination/IFC browser setup steps took 39+18, 50+17 and 47+18 seconds; its actual smoke step was 93, 89, 89 seconds. Artifact packing and upload took roughly 1–3 seconds; artifact acquisition and verification also took only a few seconds. An artifact cache is not the bottleneck.

## Reversible workflow change

* Full Jest remains mandatory on exact checkout SHA, but runs in parallel with the one default optimized build. The verified exact-head build can reach browsers without waiting for Jest. Required aggregate still explicitly requires backend, full Jest, build, all browser shards, and separate opt-in HTTPS. No changed test command/filter. The full Jest job adds a separate `npm ci` on the same lock; previous installs took 12–18s. This trades some runner work for a shorter dependency chain; actual wall-clock and runner usage require hosted measurement.
* Allow five already-defined browser groups to run concurrently rather than four, subject to repository/account runner quota. This avoids artificial second-wave execution once the V2 group is included. No new smoke runners beyond the five previously defined, no matrix coverage removed.
* The pinned Playwright 1.62.0 Ubuntu dependency installer runs `apt-get update` and `apt-get install` itself, confirmed against the installed release's `installDependenciesLinux` implementation and historical job logs. Install all Python dependencies together; then run Playwright's existing `install --with-deps chromium` before the same OCR package install. This reuses the freshly refreshed signed apt index instead of fetching it twice. Explicitly require both English and Spanish OCR language packs. Backend-only apt setup and the separate HTTPS job stay intact. No unsandboxed external package mirror, fallback browser or disabled system dependency install.
* The exact SHA, lock digest, archive SHA and every member verification remain unchanged. The build artifact is still produced only by the default build within the same run, with explicit artifact ID and 1-day retention. All actions remain at the existing 40-character official commit pins; no new actions, caches, cross-run artifact reuse, credential persistence, secrets, deployment or publishing. Optional server workspace still has a separate explicitly enabled build and security smoke.
* Full backend timing is variable; when it is the critical path the frontend split may yield little overall benefit. No hosted savings are claimed. The new workflow should be evaluated against comparable completed exact-head runs; rollback is a single workflow/test/docs commit if parallel-run quotas or install ordering are unfavorable.

Local validation: artifact roundtrip and hostile archive tests; static coverage check for every prior smoke, including V1/V2 mode and optional TLS; added job graph test for all mandatory jobs, pinned installs, same artifact identity, aggregate success gates and OCR install ordering. No GitHub workflow was triggered by this isolated local change.

## Backend complementary shard proposal (2026-12-29, after frontend split)

Actual hosted full-suite logs:

| PR / run | Backend pytest seconds | Passing tests |
|---|---:|---:|
| 40 / 52580126705 | 250.88 | 705 |
| 41 / 52582444566 | 214.13 | 751 |
| 42 / 52585519233 | 283.07 | 752 |

In PR42 the backend job ran 323 seconds including dependency installation. Default frontend build ran 37s; longest browser shard (coordination-IFC) 161s, beginning ~41 seconds after initial jobs; full frontend Jest job 148s; optional HTTPS 123s. The backend alone delayed the aggregate by about 121s after the last browser finished. This is a measured bottleneck, not a guarantee of future speedup.

The exact PR42 collection had 752 node IDs. The log's 72-test progress boundaries took approximately 33s (first 72), 70s (next 72), 43s (next 72), 39s (next 72), then smaller intervals. A whole-module lexical boundary at `tests/test_issue_archive_safety.py` (inclusive, 183 original tests before adding the partition regression) roughly divides expensive early IFC/CAD processing from later Office/workspace tests. There is no fixed whitelist of test filenames: any newly collected module belongs to precisely one of the complementary groups, including nonstandard paths. No individual module's tests/fixtures are split. Future profiling via `--durations=20` may justify revising this boundary without changing total coverage.

Both jobs install the same pinned declared backend/OCR dependencies, check out the same exact workflow SHA, collect all tests with ordinary pytest, then use the same deterministic full-module selector with shard 0 or 1. A duplicate/empty collection, unrelated deselection, post-partition mutation, skipped/xfail outcome, missing call, failed call or duplicate execution prevents a success proof. Each successful job publishes only the sorted full-collection SHA-256, total, shard ID and selected/executed counts as small job outputs; no source, test parameters, secrets, cross-run artifacts or additional actions. The aggregate requires both jobs to succeed, matching exact full SHA/count, complementary shard IDs, selected/executed equality for each, and selected counts summing to the full collection. Existing frontend/build/artifact verification and all browser and TLS tests remain required. No xdist dependency or selective path filters.

This proposal adds a second dependency setup/collection (~40s historical runner install cost) and one parallel runner; public/free or constrained runner quotas may erase savings. If module-global coupling, collection nondeterminism, new explicitly skipped tests, or runner limits cause a failure, fail closed and revert to the single full job (never silently fall back to partial tests). Local sequential validation checks independence, but hosted run is required to measure actual wall time; no guaranteed speed improvement is claimed.

Local exact prototype validation (sequential, no concurrent load imposed): 761 collected total, A selected 192: 191 passed + one existing Spanish OCR test skipped in 147.71s; the strict wrapper correctly exited nonzero with no success proof because local Tesseract only contains eng/osd (the unchanged `tests/test_cip_execution.py::test_ocr_output_equivalence_if_spanish_language_available` explicitly skips without `spa`; targeted `-rs` reproduced). B selected/executed all 569, passed in 152.25s with full collection SHA `1a01f0eb2b525088c02383f81feeb11f2c170cca8c06a256b338ca36a056faa6`. No new skip or test weakening. Both hosted jobs check eng/spa immediately after installing OCR. The split has near-even local execution time, but only hosted exact run can validate the skipped local environment-specific test and actual critical path. Static and new partition tests 18/18 passed; aggregate shell accepted a complete synthetic proof and rejected an incomplete execution count. YAML parsed successfully.

### Port to post-gate-replay current base 191b623

The exact current collection is 874 (865 pre-partition + nine new partition regressions). Full local collection SHA is `4bab603a134d44d46ac145da5c8d18b2aeb6f55789eefc9321079dbeb03507ab`: A 217 / B 657, zero overlap and exact union. All 39 existing browser invocations (including source/office literal reverification and receipt inspector), the existing separate HTTPS path, and the complete pilot-container workflow remain unchanged. Focused static/partition coverage 18/18.

Additional module timings on this exact checkout, sequential local tests: A's new documentary benchmark and gate source reverify modules 25 passed in 4.85s; B's new literal receipt/reverify, packaging, ledger ZIP, strict-identity and upload-admission modules 116 passed in 11.79s (includes existing tests in those modules; not exact incremental time). Combined with earlier actual whole-shard times, expected balance remains close enough (roughly 153s vs 164s local, not a measured full current split). Latest pre-split full suite already passed locally except unchanged missing Spanish OCR test per central integration. On historical PR42 the backend tail after browser completion was 121s; the newly added module costs do not suggest a material imbalance. A ≥60s wall-time improvement is plausible under comparable hosted conditions, not proven; other jobs/container runs may dominate, and current hosted timing must be measured before claiming savings.

## Rebalance release / received-only browser workloads (same five runners)

Measured exact PR48 product workflow 52594203310, raw step timestamps:

| Shard | Total seconds | Active smoke seconds (approx) | Dependency/browser setup seconds |
|---|---:|---:|---:|
| release-cad | 234 | 164 | 61 |
| coordination-ifc | 169 | 92 | 68 |
| native-office | 172 | 114 | 54 |
| workspace | 89 | 36 | 50 |
| workspace-v2 | 107 | 49 | 55 |

In release-cad, the five review package / archive / declaration flows took about 41.5s (19:18:04.9 to 19:18:46.4 UTC). The separate receipt-inspector and literal-receipt-inspector flows together took about 14s. Moving those seven independent, bounded browser scripts to the otherwise short **workspace** shard (which already handles project dossier receipts) would redistribute about 56s of the observed active work: historical arithmetic ~178s release, ~145s workspace, unchanged ~172s max of other browser groups. This is a plausible 45–60s critical-path reduction on comparable runners, not observed speedup. Native-office is not the spare shard here; moving the workload there would make it critical. No sixth runner or duplicate dependency/build/package setup.

PR49 product workflow 52595282361: release-cad 236s, workspace 101s, other native-office/coordination 154/162s. Workspace-v2 rose to 216s from a 153s browser/system-dependency install outlier (only 38s active browser work); such variability limits realized savings even if workload balance improves. Do not claim that every PR will gain 45–60s. The no-extra-runner change simply eliminates avoidable sequential work from the usual critical shard.

All moved scripts are standalone processes with fresh local browser and API server per script; no cross-script state or release-cad-only environment is required. The one legacy original-source script retains its installed Chromium path override and independent gate original-source replay remains on release-cad. The 52 exact existing smoke invocation lines/mode flags were compared as a multiset, unchanged; all five groups, same max parallelism, default artifact lock/SHA validation, backend full collection proofs, full Jest, distinct optional TLS build/security smoke, and required aggregate remain intact. No changed application, dependencies, fixture scope, checks, secrets or publish/deploy action. Local YAML and static tests passed; hosted exact-head run is required for observed latency.
