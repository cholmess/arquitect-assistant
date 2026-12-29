# Independent adversarial regression — CAD and IFC issue assembly

Base: master merge #15 (6cebdcc), synthetic fixtures owned by the test suite and the exact MIT-licensed external parser fixture cited below. These checks are deterministic software QA, not engineering design, CAD vendor certification or evidence of paid demand.

## Correctness failures and safeguards

| Reproduced failure | Impact | Regression safeguard |
|---|---|---|
| Native TEXT OCS insert (100,200,0) on negative Z extrusion has WCS (-100,200,0), but previous catalog returned positive X. | Mirrored marker, or block identity assigned to the adjacent wrong room. | Convert TEXT/INSERT OCS→WCS, MTEXT already WCS; reject tilted planes and nonfinite/nonplanar points. Verify nominal unit and scale-calibrated exports. |
| Duplicate CAD room ID in an omitted/ambiguous boundary was not counted across supported source tags. | A visible conflicting identity presented as unique. | Count throughout eligible source tags, including outside/ambiguous boundaries and XDATA on unsupported boundaries. |
| IfcSpace GUID duplicated by an entity with no representation was only counted in drawable spaces. | False stable identity used in reissue. | Count distinct STEP entities using both drawable and omitted rooms for each level. |
| CSV room selector matched one anchor's GUID/handle and another anchor's name. | Previous precedence silently selected one. | Union exact matches, deduplicate by anchor ID, block non-unique candidates. |
| Invalid-owner IDBUFFER had retained XDATA group 1005 handle reference; previous surgical repair accepted deletion with unchanged graphical fingerprint and clean audit. | Retained reference became dangling; metadata integrity was falsely implied. | Reject object removal if any retained DXF pointer (320–369, 390–399, 480/481, 1005) references it. |
| CAD worker inherited all application process environment variables and admitted unbounded concurrent decoders under web thread pool. | Potential credential exposure in compromised parser process; multiplied per-process resource limits. | Runtime environment allowlist, at most two active CAD workers per app process with fail-fast saturation, discard stderr, release slot after timeout/failure. This is not OS sandboxing. |
| ZIP central directory allocated by stdlib before existing file-count/size checks; rehashed garbage passed as artifact. | Resource exposure and packing wrong content as sheet. | Preflight EOCD entry count/directory ≤256 KiB, reject unsupported multidisk/ZIP64 and truncated NUL names; shallow DXF/PDF format-marker checks. Not parser/format authenticity verification. |
| A prior ZIP altered after its review must not be exportable using the old confirmation. | Stale approval. | Test actual changed archive with same sheet signatures; confirmation changes and old confirmation rejected. |

For calibration, the two explicit reference segments are LINE entities with WCS endpoints. The regression uses reference lengths 2.54 m / 1.27 m on 100 / 50 raw units, finds factor 0.0254 m/raw unit despite mm INSUNITS, and verifies the negative-extrusion text anchor at WCS (-100,50) is converted to (-2.54,1.27)m. Applying a +0.254 m X offset yields an actual standalone DXF INSERT at (-90,50) raw WCS, source bytes unchanged. Source byte changes invalidate the calibration certificate. This does not verify physical truth of user-supplied control lengths, survey, alignment in proprietary CAD, or isotropy beyond the two references.

## External CAD holdout falsification (supersedes the original positive result)

[MIT JSCAD sample](https://github.com/jscad/sample-files/blob/master/dxf/dxf-parser/floorplan.dxf) has exact SHA-256 6d761ecb1ab59664425eb1dcc6837a12611536c8e03e3f7855951a76786d159c and 1,117,143 bytes. The original audit detects 29 fixes; 24 are invalid-owner IDBUFFER records. Graphical fingerprint equality across in-memory audit covers 3,656 entities, but there are **24 retained OBJECTS/LAYER_INDEX group 360 references to those IDBUFFER handles**. Literal deletion would leave dangling pointers despite the previous successful strict re-read. The guarded workflow now refuses normalization and produces no normalized CAD or overlay. Do not infer scale from INSUNITS or use the earlier nine markers as proof that this external file can be processed safely.

Reproduce (licensed sample not stored/redistributed in repo):

    python scripts/benchmark_cad_holdout.py /path/to/floorplan.dxf

Expected status: blocked_expected, with explicit refusal and zero normalized bytes emitted. Native CAD repair or a future separately reviewed read-only original-source / standalone overlay path is preferable to silently removing dependent metadata.

## Remaining release controls

- Hashes bind exact uploaded bytes and internal manifests, but they are user-recomputable. They are not digital signatures, authenticated approvals, or evidence of CAD/PDF render equivalence. Preserve sources.
- The per-process CAD worker cap cannot enforce quotas across replicas. Before network deployment use container/cgroup, memory/CPU and request/rate limits, dedicated filesystem identity, read-only mounts and no network access for parsers, tenant authorization, signed issue records if authenticity is needed, and monitored queues.
- Unsupported/nonplanar geometries and ambiguous identities must remain blocked. Do not optimize benchmark numbers by reducing abstentions.
