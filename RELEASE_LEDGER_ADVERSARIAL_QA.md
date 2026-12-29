# Release ledger / gate receipt adversarial QA

Baseline d84e33b reproducibly accepted a rehashed receipt after:
- removing a real extra PDF page from `unmapped`, adjusting status/counts, and recomputing its self-hash;
- moving the PDF text bounding box outside the actual page;
- replacing the gate's binding source hash with an unrelated valid-format SHA;
- claiming identical original XLSX/CSV/DOCX source hashes for distinct roles and recomputing all nested proposal/preview/receipt hashes.

The ledger already reread actual output Office/CSV bytes, compared coverage, and never granted professional approval. This patch adds internal consistency checks, not cryptographic authorship:

1. Gate reports retain the exact binding CSV bytes as base64 and an explicit bounded inventory of parsed PDF page counts, CAD layouts/issued layout candidates, and unsupported artifacts. Ledger rehashes/decodes the binding CSV, validates each binding against the current register, and reconciles every evidence location with the corresponding file inventory and the full unbound/unsupported sets. Older gate receipts without this evidence must rerun the control.
2. Gate evidence carries actual display-space text bbox and page rotation. Ledger recomputes the transformation from unrotated coordinates and the configured normalized region, checks bounds/containment, and verifies actual CAD field handles are distinct, not reused across sheets. Original browser JSON bytes remain the download source.
3. Transparent CAD layers/attributes and unresolved dynamic titleblocks abstain in the gate. Native Office output rescans continue to block hidden/dependent XLSX/DOCX and coordinate/value mismatches even if the modified output hash, verification hash and outer receipt are rehashed.
4. Independent original source hashes must be distinct. A file with a reported proposal cannot claim the same source/output digest, while a file with no proposals must retain its source digest. Coverage still requires every and only declared role/cell. The outer ZIP rejects NUL-truncated/nonregular/unsupported compression entries.
5. Ledger manifests explicitly distinguish which bytes were reread and which were not, and always retain drawing-content review and professional approval as false.

**Positive forgery control:** If an attacker deliberately changes *both* the claimed PDF page count and unbound-page set/status, then recomputes the self-hash, the ledger still accepts the internally consistent receipt for human drawing review. This is unavoidable in this workflow because neither original PDF/DXF nor a trusted authenticated gate signature is supplied to the ledger. The fixture demonstrates the boundary rather than claiming a security property we cannot establish. The matching register identifies the supplied version; it is not independent proof that it is the latest authoritative version. Likewise original tabular source hashes are claims unless those source bytes are independently provided. A release requiring authoritative provenance must rerun the gate from actual PDFs/DXFs and retain trusted source evidence or an authenticated signature. No content/technical approval, authorship, impact-completeness or original source verification is inferred.
