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

## Three exact whole-module backend shards (30 December 2026)

Recent completed hosted product runs establish a new backend bottleneck.
Rounded job wall seconds use first/last raw job-log timestamps; pytest
seconds and collection counts come from the actual final pass lines.
Browser floor is elapsed time from the first job's start to last of the
five browser jobs' end, including build, install and scheduling between jobs.

| Run | Collected | A pytest / job s | B pytest / job s | Browser floor s |
|---|---:|---:|---:|---:|
| 52648935412 | 1723 | 323 / 388 | 233 / 263 | 271 |
| 52650051760 | 1752 | 339 / 396 | 266 / 297 | 643 |
| 52651918720 | 1758 | 334 / 367 | 320 / 359 | 292 |
| 52653265923 | 1758 | 394 / 445 | 302 / 339 | 286 |
| 52655832121 | 1890 | 406 / 438 | 494 / 539 | 347 |
| 52658816720 | 1922 | 594 / 637 | 492 / 535 | 377 |

All six runs ultimately passed. The second run's unusually slow workspace
browser alone took 599s. Backend was otherwise critical in five of six
observations. Last run's two backend shards together spent 1,086.03s in
pytest, independently installed pinned project dependencies and signed OCR
packs, and produced matching full-collection hashes. A third independent
runner can plausibly reduce the critical backend tail; a fourth is less
attractive because browser floor is already ~377s for that last run.
Even three-shard improvement is a hypothesis, not a measured hosted result.
Additional runner installation, queueing, mirror variability, concurrent
master/PR runs and expanded suites may limit it. No billing or quota
assumption is used, and there is no extra browser runner or skipped suite.

The static lexical A/B split has grown unevenly. Use deterministic greedy
whole-module assignment into three bins, first by descending estimated
module weight, ties by module path, then smallest bin and fixed index.
Weights are scheduling hints, not acceptance criteria. The latest raw
slowest-20 timing phase sums per module are recorded in the runner; residual
per-test proxy 680ms/280ms reflects the legacy A/B measurement after those
reported phase times, not a measured full module time. For several newer
modules that were not in the hosted run, existing local focused suite wall
measurements provide bounded scheduling hints: mixed revision 24 in
134.27s; selected revision + CLI 25 in 89.66s (shared aggregate proxy,
not individual timing); selected native 16 in 25.38s; selected portal 5 in
18.92s. Unmeasured/new modules still participate using count-based proxy.
No runtime timing dependency, cross-run cache, separate checkout of
unreviewed code, or pytest filtering beyond the exact partition.

The actual prospective checkout after the two additional static tests
(derived from 344e969) collected **2,413 unique IDs in 162 modules**.
Verified using the real pytest collection hooks of all three shards:
A 765 IDs/53 modules, B 787/54, C 861/55, union exact, no overlap.
Collection SHA-256 `962a1e45c2061d87003f72ea4e03ce04474fae2829e58ac2a8d72034a720e856`;
partition SHA-256 `fa1b4b2586be6795daf2ec174b15a63e0e7695ec401c54171e0a4b807e6b40ca`.
The projected weights 498.63/498.40/498.47 proxy seconds show near-even
**estimated** load, not actual execution seconds. No claim about new hosted
wall time. An actual smaller seven-module suite ran all three shard subprocesses
with the full exact-collection proof and 14 passing IDs summed once.

Each shard retains independent full collection, explicit checkout SHA check,
both OCR languages and complete execution accounting; all skip/xfail,
early deselection, wrong/duplicate/missing call and empty-shard guards remain.
All three emit identical full collection and ordered partition digests,
shard count and selected/executed counts; the aggregate requires all results
successful, three distinct expected shard IDs, matching SHA proofs, positive
counts and exact selected union count. Exact partition disjointness and
coverage are tested; synthetic aggregate shell tests reject failed/skipped/
cancelled or differing shard/digest/count proofs. Existing A/B names,
aggregate name, frontend full Jest/build/artifact binding, five browser
groups and both mandatory optional-HTTPS check names remain. No branch
protection edits, action version changes, skipped calls, or timeouts changed.

Local focused static/runner tests 43/43 passed; collection-only check of
the actual tree above does **not** substitute for the complete hosted run.
Accept only after exact hosted complete-green checks and compare subsequent
runs before claiming a measured benefit.

## First hosted three-shard result and same-five browser balance (PR95)

Exact product run `52662331424`, PR95 head `7bffa0dae7c91e382fca582bd5961eb9e3142ed9`,
checkout merge `9436f7d`: **all 13 jobs succeeded**. Backend collection
1,994 exact IDs, A/B/C 553/680/761 all selected/executed; matching full
collection SHA-256
`69d829659c0043884abc5e36a1ffac9acaebe3f48109ab7f3df83405614fa87d`
and partition SHA-256
`d85d071f59958704f6415ec4c28d84a6ff1129ac1b99a5768e32b397d56ebee4`;
aggregate logged all three equal proofs and exact counts. Pytest A/B/C
345.40/293.60/396.08s, job wall 388/347/706s. Max actual pytest fell
from 594.29s in the earlier observed run 52658816720 to 396.08s.
The exact PR94 product run 52660471750 collected 1,957 IDs (A 611.71s,
B 377.60s); its elapsed wall time was 673.439s. However C's dependency
step spent ~308s before pytest, with signed apt package download of
9,478 kB in 3m56s (40.1 kB/s), recovered without intervention. First
job start 02:23:04.798 UTC to aggregate finish 02:34:59.087 (~714s);
Thus no end-to-end speed gain in this first run.
The extra dependency runner creates exposure to unpredictable mirror
latency; do not weaken signed OCR installs, add an unqualified cache
or rerun a successful job to improve the metric.

A separate, structural bottleneck is browser workload concentration: exact
PR94/95/96 coordination jobs lasted 622/634/610s respectively. PR95
coordination-ifc job 634s (active ~573s, normal setup ~61s); notably
not a dependency stall. Compared with earlier run 52658816720, PR95 included four additional
independent smokes (18→22; the exact PR94 already had 21). Raw PASS timestamp
interval estimates:

| Added local operator script | Seconds |
|---|---:|
| smoke_local_guided_ordinary.py | 78.5 |
| smoke_local_native_stationery_profile.py | 49.6 |
| smoke_local_mixed_revision_portal.py | 26.6 |
| smoke_mixed_stationery_profile.py | 56.4 |
| Total | 211.1 |

Existing guided mixed composer interval 46.1s. Each script creates its own
ephemeral loopback server, token and browser, independent of earlier
invocations. The same-five-runner change moves the four newly added
scripts unchanged into a dedicated mandatory `workspace-v2` step and the
guided mixed composer into a dedicated mandatory `release-cad` step.
No site/source/credential state is shared across scripts or groups.
PR95 other browser jobs: workspace-v2 151s, release-cad 193s, workspace
238s, native-office 224s. With those same timings and no other variation,
workload arithmetic suggests workspace-v2 ~362s, release-cad ~239s,
coordination ~377s, max browser job ~377s instead of634s. This is not a
measured new hosted timing; subsequent added scripts and backend critical
path may alter aggregate impact. No extra runner, altered timeout, install,
artifact, checkout, security/feature flag, or skipped test. All prior
mandatory invocation lines including environment mode flags are preserved
as an exact multiset; static checks pin the new groups and single
occurrence. Host all-green remains required.


### Actual compute footprint and cost constraint

Ordinary standard GitHub-hosted Linux compute in this repository is free under
the current public-repository policy, but the owner's account invoice has not
been inspected. All jobs use standard ubuntu-24.04; no larger paid runners,
retention increase or new browser runner. Actual summed job wall times (not
billed minutes): PR94 48.17 + master 47.49 = 95.66 runner-min; PR95 55.35 +
master 54.53 = 109.88 runner-min. PR96 product 49.99 runner-min plus container
2.33, all exact checks green. Artifact bytes approximately 2 MB per product
run, expire after 24 hours. The three-shard compute footprint grew; continue
measuring after same-five browser rebalance before further optimization. Do
not run redundant workflow retries, increase paid capacity or remove required
checks for perceived cost savings.
