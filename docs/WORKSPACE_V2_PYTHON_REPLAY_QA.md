# Independent offline workspace v2 Python replay (not enabled)

This prototype adds `workspace_extensions_v2.py` but does not import or mount it from the application, write local/remote storage, or modify v1 endpoints. It independently replays the proposed v2 event ledger against the same fully verified v1 source history and returns derived graph/milestone data. The additive `dossier_at_history` helper captures exact historical prefixes from the existing Python replay after validating the whole supplied dossier including its tail. Detached data can be modified by a caller without changing source history or replay seeds.

## Cross-runtime parity

The actual JS generator `scripts/generate_workspace_v2_fixture.mjs` produced `backend/tests/fixtures/workspace_extensions_v2.json` (59,561 bytes; SHA-256 `65b43b4a4348e2e595233e04af5e33b9d4fe8e839f978dab974b1ab062c63f4c`). It includes a legacy project, new retail route, graph confirmation, legacy graph migration, new readiness/submission/decision with non-ASCII receipt, legacy milestone migration, upstream revision invalidation, and **16 exact historical v1 envelope hashes**. Python reproduces all derived graph/milestone objects, all history envelope hashes, graph fingerprints, root blockers, readiness and milestone history freshness exactly. The test runs the actual integrated JS generator again when available and checks identical fixture bytes; an external reviewed checkout may be specified by `WORKSPACE_V2_FIXTURE_GENERATOR`.

Adversarial tests recompute all outer hashes, then challenge omitted/forged anchors, orphan/duplicate extensions, altered creation identity, graph cycles/unknown nodes, premature confirmations, unwitnessed/mutated legacy snapshots (including rehashed inner fingerprint), reserved IDs/opaque metadata, 129 distinct history references, stale forward updates, malformed/duplicate-key JSON, and the Python-specific bool/int equality trap (canonical JSON comparison rejects apparent equal witness counts represented by booleans).

Two independent lifecycle findings: identical same-millisecond reopen/re-review/re-submit can restore legacy snapshot field bytes, but the v2 stage cursor still invalidates prior readiness/submission/decision and rejects re-anchored stale events. Also, two different milestones can have identical inner event hashes (legacy event digest omits milestone ID). The v2 anchor map therefore uses **(milestone ID, inner event hash)**, preventing the later milestone's anchor from falsely refreshing the earlier one. The test checks identical hashes across two milestones at different history sequences and correct separate freshness.

## Bounded prototype

Shared budgets: 8 MiB portable input and derived output, 500 extension events/project and 1,000 total, 128 distinct historical prefixes, 100,000 full-source history visits, 16 MiB total canonical historical-state cache, 128 MiB cumulative canonical derived replay work, 50,000 graph-confirmation hash operations. Graph and legacy milestone size/count bounds remain in force. Server-side prototype additionally fails closed on unsuitable metadata (opaque/data URI text, unsafe IDs and noninteger JSON numbers); these are not raw source-file transfer channels.

Measured local synthetic envelope 166,893 bytes / 408 base events / 100 distinct anchored graph operations replayed in ~1.84 seconds; extending to 129 distinct prefixes rejected in ~2.48 seconds. Single local measurement, not a production capacity SLA. V2 should remain disabled until full parity/UX/persistence/security review, including browser-wide lock/server CAS and no silent migration/downgrade. A self-consistent fabricated history can still be synthesized: digests and structural replay prove internal consistency, not professional identity, authority acceptance, external signatures, or an actual construction approval.

Run targeted tests with Node and installed backend deps:
```sh
cd backend
python -m pytest -q tests/test_workspace_extensions_v2.py tests/test_workspace_history_replay.py tests/test_retail_workspace_templates.py tests/test_server_workspace.py
```
