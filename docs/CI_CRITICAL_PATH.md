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
