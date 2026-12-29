# Strict documentary gate: synthetic 40 sheets / 80 native targets

**Scope and evidence:** exact local code base `833387121dd41c2f0ddd0fdd6259ac73e6d8f46f`, with unchanged application and worker limits. Original synthetic sources generated in memory by `scripts/benchmark_gate_capacity.py`; no generated PDF/DXF or customer files saved/published. Actual HTTP API handlers via in-process ASGI and genuine isolated workers, one request at a time, no external network or deployment. The generator supplies 40 different literal sheet IDs and three expected revisions; PDF page order and CAD layout order are different independent predetermined permutations, layouts have unrelated names. Each native position includes 45 modest generated line segments, PDF additionally has five text lines outside the title field. This is a **target-count stress test, not a large/complex real plan benchmark**. File sizes are far below the 15 MiB per-file / 50 MiB aggregate cap; no economic or labor-saving conclusion.

## Actual baseline, local Linux

Input PDF 316,166 bytes; DXF 286,719; register 835; explicit independently derived binding CSV 2,238. Independent truth CSV SHA `1001eba28bca6eb5903e8609f651797902e728dafe3c1dba4ca892dd92f4a826`. Corrected measured-run input PDF SHA `af518852ae2839cece997a78c2312f117e2eaef22fd5f001573c17c7b2497b53`, DXF SHA `323084c25859aef47e52e97920ecfa8a35a0fa82d30f9461e9ec09e359047e28`; register SHA `499af1548c0fec5a65bca4d2af9e7f30b35a8ddfdb0ca99521f3404023e6212a`; bindings SHA `3b663b45c2af9a207eefcd41cb503f074b2e637cf6dcfa204f07301b93351f9e`. File writer IDs may differ on a new run; the independent truth is fixed, and each run verifies its own exact byte bindings.

| Actual isolated endpoint | Wall seconds | HTTP response bytes | Sampled peak parent+worker RSS MiB | Outcome |
|---|---:|---:|---:|---|
| candidate discovery (80 positions) | 0.599 | 44,546 | 221.00 | 40/40 exact independent page/layout/code/revision pairs, zero false pairs; confirmation required, gate not performed |
| ordinary strict gate with explicit truth bindings | 0.796 | 67,391 | 221.96 | 40 expected, 40 metadata verified, 0 review/unmapped/unsupported; strict-native-literal/v2 |
| exact original-source gate replay | 0.860 | 1,902 | 222.98 | exact semantic reproduction, receipt hash bound, no professional approval/authorship/current-project or whole-drawing proof |

Baseline sum 2.255 seconds of actual sequential HTTP endpoint wall time (does not include generation, upload over real network, user review/mapping or end-to-end office work). Strict receipt raw SHA `39d2d6542f6c93406f1f045ea9408fefb6bb90b76f49f1a4ef77dfc46d986b91`, report SHA `39e9a517430c6cd479cbac669c8226dc978b03d1a604069814468866122d95dd`, replay proof SHA `77348ff17aad7e2f252314a5ec9fd842a332a686d1f58a1ad1404c2a1f8b6218`.

Measurement: sampled RSS sum (API/fixture-generating parent plus actual launched CAD subprocess PID, 10 ms requested interval), not PSS or a true instantaneous maximum. Parent baselines 144.62–147.31 MiB; child sampled peaks 74.45–75.53 MiB. The sandbox procfs lacks the per-thread `children` file; an initial functional run therefore did **not** measure child memory. Corrected benchmark observes real Popen PID without changing launch args, process limits, or transport, checks exactly one subprocess per request, samples its own /proc status, verifies every child is reaped and no measured descendant remains. A first generator attempt used an invalid discipline name and correctly got HTTP422; corrected to the supported `agua_potable` enum before actual capacity runs. No product validation was modified.

## Adversarial cases, same 80-target ceiling except intentional over-cap

| Variation | Candidate result | Independent ordinary gate (truth bindings) |
|---|---|---|
| duplicate PDF literal replaces another code | 38 exact, one duplicate and one missing | package review required, 39 metadata / 1 review |
| hidden PDF title under white overlay | 0 candidates, incomplete global PDF coverage | review required, 39 / 1 |
| stale revision at one position | 40 pairs, explicit PDF revision mismatch warning | review required, 39 / 1 |
| added unreadable DXF (80 valid positions retained) | 0 candidates, incomplete global CAD coverage | review required, 40 individual matches but **1 unsupported file** |
| 39 expected, two unregistered valid positions | 39 exact pairs, 2 unregistered observations | review required, 39 individual matches but **2 unmapped** |
| appended extra PDF page (81 targets) | HTTP422 explicit 80-target limit; no candidate output | not run as acceptance case |

Adversarial discovery wall 0.435–1.034 seconds, sampled peak 217.61–223.37 MiB; all accompanying ordinary gate runs remained review required (maximum sampled combined RSS across all 14 calls: 223.62 MiB, unsupported-file gate). Crucially, individual metadata match count is not total package approval. Discovery only suggests unique literal pairs among supplied supported positions, never silently approves sheets. The tool does not infer whether missing files should have been supplied in a real project, and strict raster/glyph checks do not certify rendered drawing visibility or design.

Reproduce locally with the existing Python environment: `python scripts/benchmark_gate_capacity.py`. Script emits only hashes, counts, timings and aggregate diagnostics. No CI change, deployment, external calls or generated source outputs.


## Actual visible 40-sheet browser path

A fresh local optimized default frontend build on the same base passed. Actual Chromium via loopback Uvicorn and the same in-memory synthetic generator, no source files written: register visibly 40 expected, candidate banner **40/40 unique**, one explicit copy action prefilled all 40 PDF page input values matching independent truth, then explicit checkbox confirmation and separate gate action. Gate stayed disabled before confirmation; no auto-verification calls; emitted binding CSV bytes exactly matched the independent truth including all PDF/DXF locations. User-visible strict gate showed 40 metadata coincidences, mobile 390px no horizontal overflow. Observed scan-to-visible 1.148s, copy and *automated* checks of all 40 UI rows 0.835s, gate-to-visible 1.166s. These are UI response and automated assertion timings, not human review duration or promised savings. The long editable table still represents 40 separate declared links requiring human review. Browser test uses the actual existing controls, not simulated UI. Reproduce after local default optimized build with `CHROMIUM_PATH=/path/to/chromium python scripts/smoke_gate_capacity_browser.py` (existing Playwright test environment).
