# Document API admission and concurrency: local evidence

This is one local burst benchmark, **not a capacity SLA, production load test, or real-office workflow validation**. The benchmark uses the actual application ASGI interface and native worker processes via HTTPX ASGITransport, with no network, deployment, or external traffic. The client and web application share a Python process for this benchmark; reported peak process-tree RSS is the approximate sum of parent and descendants (shared pages may be double-counted). RSS sampled every 50 ms, not an allocator high-water mark. Host visibility: 9 CPU affinity, 10,206,448 KiB MemTotal; cgroup CPU/memory limit files were not visible to the benchmark. The shared host may have concurrent development activity.

## Reproduce

Install backend requirements and run with the exact licensed public inputs already used by `benchmark_ifc_products.py` and `benchmark_ifc_runtime.py` (BSI 2020 Medical-Dental Test Files, CC BY 4.0). The script checks input SHA-256 and does not fetch or redistribute models or drawings. CAD and Office fixtures are built synthetically in memory: 500 closed rooms and tags plus 5,000 wall lines in DXF; 100 direct rows each in an ordinary DOCX table, XLSX worksheet, and CSV, explicitly mapping 20 changes across three roles. Office files are genuine native OOXML fixtures, not renamed CSVs.

```bash
python scripts/benchmark_document_admission.py \
    --clinic /path/to/licensed/clinic.ifc \
    --electrical /path/to/licensed/electrical.ifc \
    --slots 2 --kernels 2 --full --output /tmp/load-two.json
python scripts/benchmark_document_admission.py \
    --clinic /path/to/licensed/clinic.ifc \
    --electrical /path/to/licensed/electrical.ifc \
    --slots 1 --kernels 2 --full --full-concurrency 5 --output /tmp/load-pilot.json
```

Each workload is exercised with simultaneous bursts of 1, 2 and 5. Stable source-bound results are compared by exact canonical output hashes. Full plan export independently checks each manifest-declared artifact hash against the ZIP members, then compares stable content metadata with dynamic output-file hashes excluded (native DXF/PDF identities and ZIP timestamps are not deterministic). Health requests are also sampled in the current script. Successful requests must yield 262 actual clinic room anchors, 500 synthetic CAD anchors, and 60 declared Office changes across the three artifacts. Over-limit declared and actual streamed requests must return 413, and saturated admission returns 429 with Retry-After 5. No subprocess remains at each burst boundary in a successful benchmark run.

## Initial geometry/CAD snapshot

Central geometry `19ed02f` plus locally applied Office isolation `e01c0ec` (combined local `bf57358`) had the earlier CSV-only closure core. Therefore its Office 422 responses are not used as an Office performance measurement. This was detected immediately and the tested DOCX/XLSX adapter/core code was incorporated into separate local snapshot `1d23d97`; the Office isolation tests passed there. The geometry/CAD paths in these snapshots are unchanged by the Office adapter import.

| Workload | Burst | 200 / 422 busy / 429 | Median success (s) | Burst wall (s) | Peak tree RSS (MiB) | Peak children |
|---|---:|---:|---:|---:|---:|---:|
| ifc_catalog | 1 | 1 / 0 / 0 | 3.539 | 3.546 | 527.2 | 1 |
| ifc_catalog | 2 | 2 / 0 / 0 | 3.788 | 3.951 | 901.0 | 2 |
| ifc_catalog | 5 | 2 / 0 / 3 | 3.274 | 3.399 | 912.1 | 2 |
| cad_catalog | 1 | 1 / 0 / 0 | 0.696 | 0.702 | 314.9 | 1 |
| cad_catalog | 2 | 2 / 0 / 0 | 0.803 | 0.84 | 388.1 | 2 |
| cad_catalog | 5 | 2 / 0 / 3 | 0.958 | 0.997 | 388.3 | 2 |
| mixed_2 | 2 | 2 / 0 / 0 | 2.355 | 3.441 | 580.6 | 2 |
| mixed_5 | 5 | 2 / 0 / 3 | 1.865 | 3.042 | 580.4 | 2 |
| ifc_generate | 1 | 1 / 0 / 0 | 81.137 | 82.272 | 905.4 | 2 |
| ifc_generate | 2 | 1 / 1 / 0 | 97.579 | 98.52 | 1014.0 | 2 |
| ifc_generate | 5 | 1 / 1 / 3 | 98.126 | 98.394 | 1081.9 | 2 |

Pre-fix heavy+Office (CSV-only core rejected Office) nevertheless reached three native children (two IFC plus one CAD worker), 1,091.8 MiB peak process-tree RSS, 94.125s wall. This is not used as an Office success rate. Header and streamed oversized requests both returned 413 and health remained 200.

**Critical finding:** two full requests admitted under two-slot policy did not deliver two packages. One completed, the other spent 15.495s at the independent native IFC gate then returned 422 `Motor IFC ocupado`. Burst five similarly gave one success, one 16.162s kernel-busy 422 and three immediate 429s. All successful full package stable content SHA-256 were `af87fa0e60801090595962a19c5e139e3f50251826ee3b62821b7c83c5c72e16`; all file hashes referenced in each manifest independently matched actual archive bytes. Light IFC evidence hash `675edb87dd262c908e901226e7e1c94c48369867487a702e6948f3a4e62c02c4` and CAD `c912a7af4a287eb3a69069f36066782b3dcdfabc6f4752e8f62b0740c3770517` also matched across all successes. No child survived any burst.

The fix reserves the full document budget atomically on heavy routes, rather than consuming one permit and discovering late that the request needs two kernels. This preserves two-slot parallel light processing while promptly rejecting other document work during heavy generation.

## Weighted snapshot: native Office and light throughput

This second measurement uses local combined snapshot `906b68f`, with the latest Office adapters and isolation as verified on the separate branch, plus weighted heavy exclusivity `639bfa6`. CAD/Office source files are regenerated for each benchmark process (their native container metadata/IDs can differ between runs); exact result comparison is within each run on identical source bytes, not a claim about comparing separately regenerated DXF/Office containers. The same actual IFC source SHA remains fixed in both measurements.

| Workload | Burst | 200 / 429 | Median success (s) | Burst wall (s) | Peak tree RSS (MiB) | Peak children | Max sampled health (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| ifc_catalog | 1 | 1 / 0 | 6.032 | 6.047 | 527.7 | 1 | 99.82 |
| ifc_catalog | 2 | 2 / 0 | 4.22 | 4.645 | 892.1 | 2 | 9.43 |
| ifc_catalog | 5 | 2 / 3 | 4.386 | 4.63 | 916.0 | 2 | 110.26 |
| cad_catalog | 1 | 1 / 0 | 0.902 | 0.915 | 313.8 | 1 | 1.19 |
| cad_catalog | 2 | 2 / 0 | 1.857 | 1.933 | 385.0 | 2 | 222.65 |
| cad_catalog | 5 | 2 / 3 | 0.976 | 1.013 | 386.5 | 2 | 3.12 |
| office_preview | 1 | 1 / 0 | 2.153 | 2.159 | 317.4 | 1 | 264.93 |
| office_preview | 2 | 2 / 0 | 0.862 | 0.878 | 394.6 | 2 | 6.32 |
| office_preview | 5 | 2 / 3 | 0.753 | 0.761 | 394.1 | 2 | 1.64 |
| mixed_2 | 2 | 2 / 0 | 2.859 | 4.699 | 578.1 | 2 | 28.64 |
| mixed_5 | 5 | 2 / 3 | 3.815 | 5.606 | 578.6 | 2 | 304.68 |

Real mixed Office + IFC burst five had two successful requests (2.041s Office and 5.589s IFC) and three immediate 429s. All Office successful previews carried the same exact report hash `534ee2c299e7ccfcb849d2879e5a115a596620ddd279d7d9f3a7dff4fc19f50f`, with 60 proposals across 20 changes and three required roles. The fixed real IFC catalog hash matched the first run. CAD results matched each other within their regenerated fixture run. The actual Office worker endpoint also passed a separate exact member/receipt comparison and independent native DOCX/XLSX reread regression (four targeted isolation tests on this combined branch).

### Post-fix actual heavy burst

With two document slots/two IFC kernels, the two-model clinic generation burst of 2 produced **one 200 in 97.942s and one immediate 429 in 0.001s**; 98.033s total. This replaces the pre-fix delayed busy 422. Peak RSS 905.9 MiB, two native children maximum, none remaining. Native transport wall stages 40.477s and 77.706s (in parallel); application work including package rendering extended the total. The returned stable content signature remained `af87fa0e60801090595962a19c5e139e3f50251826ee3b62821b7c83c5c72e16`; every manifest artifact SHA matched actual bytes. Max sampled health latency 751.36 ms on the shared host: health remained available, but this is not a tight event-loop latency SLA. Full generation is a roughly minute-and-a-half operation on this fixture, not equivalent to a 3–6s room catalogue. The native stage is already approaching its 90s wall ceiling on this shared host; more complex files can be rejected and require dividing scope.

Mixed burst five (heavy generation, Office, CAD, IFC catalogue, second Office): **one exact full 200 in 92.748s and four immediate 429s (0–1ms)**; 92.851s wall. Peak tree RSS 981.1 MiB; native stage wall 33.463s and 71.584s, two native children maximum, none remaining. The same full content signature and every manifest-declared artifact hash were verified. Max sampled health latency 578.63 ms. Both the oversized Content-Length and a real unknown-length streamed upload returned 413; health returned 200 afterward. Across all these weighted bursts we observed no 422 contention failures, unexpected 5xx responses or surviving children. Raw machine-readable records are in `scripts/benchmark_results/document_admission_pre_weighted.json` and `document_admission_weighted.json`. The script includes source digests for regenerated CAD/Office fixtures in future runs (those two recorded runs have the source byte counts and exact result signatures).

## Pilot capacity recommendation

- On a dedicated container with at least 8 GiB available memory and two CPU cores, start **one ASGI worker with `ARCHITECT_MAX_DOCUMENT_REQUESTS=2` and `ARCHITECT_IFC_MAX_KERNELS=2`** after weighted admission. This configuration admits two light operations, or one exclusive full generation/reissue. The benchmark demonstrates both cases, not two simultaneous full packages. A 5-request light burst admits two and immediately rejects three; a heavy-first mixed burst admits one and immediately rejects four.
- On smaller/unknown/shared hosts keep the conservative auto/explicit one document request and one kernel; latency at one native kernel was not measured in these particular full-generation runs. A two-kernel heavy operation has two independent 3 GiB address-space ceilings; these are not RSS reservations. Before weighted admission, independent CAD could add a third 3 GiB ceiling in the same process. The measured peak (~1 GiB) is not an upper bound across all admissible IFC, DXF, Office and ZIP contents. Provision cgroups and test worst-shaped supported data.
- On this specific licensed 13,003,205-byte architecture + 6,800,204-byte electrical package, full generation succeeded in ~81–98s across local observations. It would be misleading to sell catalogue (~3–6s), CAD (~0.7–1.9s) or small Office (~0.75–2.2s) rates as end-to-end plan generation throughput. Even the one-success throughput (0.61–0.73 packages/min during individual bursts) is not a sustained rate. Do not promise latency for untested projects or model complexity.
- The `Retry-After: 5` response is an explicit retry hint, not a reservation; a heavy package may hold its permits much longer. Do not retry aggressively without bounded backoff/jitter. A durable tenant-aware job queue, progress/cancel semantics and object storage with strict retention would improve the user experience versus a long HTTP request. Ingress/body/timeouts, slow-upload controls, tenant authorization, and cross-replica admission are still deployment requirements, not supplied by this process-local gate. Existing per-native-worker CPU/wall/response ceilings may reject more complex projects; there is no FIFO fairness or user/tenant prioritization.
- The next performance bottleneck to profile is full IFC native geometry plus package rendering (the slower native stage measured ~72–78s on the weighted combined workload). Preserve exact content signatures and output verification. Do not weaken validation or infer unsupported engineering capabilities to improve apparent throughput.
