# Local specialty draft handoff to project dossier

No new service, browser route, or approval status. The project dossier's
existing **Adjuntar evidencia** workflow accepts files up to 50 MiB, hashes
bytes in the browser, and marks the dossier item as `received`, never as
reviewed. The dedicated specialty archive is capped at 48 MiB compressed and
uncompressed, so its exact ZIP already fits this generic evidence path.
The separate typed receipt-inspection path is capped at 8 MiB and does not
recognize these manifests; it is deliberately not changed. In particular, do
not attach a generated `DRAFT`/`UNVERIFIED` sheet as a verified project issue.

For a lightweight portable inventory (no original IFC submission):

```sh
# Already generated exact ZIP from local dedicated specialty worker.
timeout -k 2s 90s python scripts/export_large_specialty_receipt.py existing-draft.zip --output draft-received.json
```

The export enforces the same exact bounded ZIP, self-digest, manifest
population, declared scope/lineage and DXF line/source-tag/nominal viewport
checks as the independently reviewed specialty comparator. The JSON is capped
at 16 KiB, covers exact archive bytes, raw manifest/PDF/DXF member SHA-256 and
sizes, manifest canonical digest, declared original source SHA-256 and full
requested level/band/scale/paper, direct and descendant selected/included/
omitted counts, excluded/unselected population and exact DXF segment digest.
The current project revision is **not** proven by any of these fields.
The compact receipt is a reproducible summary, not a signature; anyone with a
coherently altered archive can produce a new receipt. It is not an independent
original-IFC, PDF-vector/render, geometry/design, signature, approval or
whole-level validation. PDF is only header and raw member hash checked. Even a
synthetic resealed invalid PDF can pass that limited check, explicitly tested;
no code calls the PDF valid or compares its drawing content.

1. Operator checks the actual project item and expected revision independently.
2. Retain the exact original ZIP and source separately in the authorized project
   file store. No source or derived document is sent by the receipt exporter.
3. In the dossier use **Adjuntar evidencia** (not typed receipt inspection),
   pick the exact ZIP and/or compact JSON. Evidence status remains received;
   review of drawing content and project revision remains human work.
4. For a later audit, reacquire the identical ZIP and reproduce the portable
   receipt locally, comparing exact receipt and member hashes. A dossier hash
   alone cannot restore or prove the underlying bytes.

Previously measured actual licensed BSI model runs: direct structural ZIP
278,291 bytes, direct HVAC ZIP 426,874 bytes, expanded HVAC ZIP 855,614 bytes.
All fit the existing generic attachment cap; these actual artifact bytes were
not retained as product fixtures or rerun for this handoff. The compact helper
was tested against freshly generated synthetic direct and expanded archive
bytes and self-consistently rehashed contradictions. No raw licensed assets or
customer documents published.
