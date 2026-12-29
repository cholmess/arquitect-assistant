# Original-source CAD analysis (opt-in API)

A DXF that fails the strict audit may still contain readable explicit source anchors. It is **never** normalized or treated as a verified complete CAD document by this workflow. The source may still require native CAD repair.

## Workflow

1. POST the source DXF to `/api/v1/cad-base/analysis/preview` (multipart `file`). Inspect the exact source hash, known metadata warnings, retained layer-index references, units, base point, layout names, graphic fingerprints, and candidate annotation/line layers.
2. After the user explicitly confirms that the named original should only be read without repair, form a certificate:
   ```json
   {"source_sha256":"<exact preview sha256>","confirmation_sha256":"<preview confirmation sha256>","confirm_analysis_only":true}
   ```
3. For `POST /annotation/catalog` (same API prefix), include the certificate under `source_analysis` in the existing JSON `manifest`. The configured explicit annotation layer and unit confirmation are still required.
4. If units need independent calibration, send the same certificate in the optional JSON-string multipart field `source_analysis` to `POST /calibration/lines`. Include it in the calibration request JSON for `POST /calibration/preview`, alongside the usual exact source hash and two independent measured lines. The resulting calibration confirmation binds that same analysis report. Annotation catalog requires matching source-analysis modes.
5. Select anchors by exact IDs, preview `POST /annotation/propose` with the existing contract/rules, and confirm the separate proposal SHA for `POST /annotation/export`. The archive contains the original bytes, standalone overlay DXF(s), contract and review report. Neither altered nor normalized source is emitted. The review records the original source analysis report and retained warnings.

The ordinary strict endpoints, including room/boundary catalogs, normalization, full-copy export, arbitrary overlay contracts, source revision and reissue, are unchanged. There is no permissive switch in their configuration. The analysis confirmation is content-bound and is recomputed, not a signature authenticating a person's identity.

## Safety boundary

- Allowlist only audit code 202 with exact byte-located invalid DICTIONARY keys or owner-0 IDBUFFER records. Reject unknown fixes, audit errors, excessive fixes/references, and changes to graphic fingerprints, layout/block records, layers, units, version and base point.
- References to an invalid-owner IDBUFFER are accepted only in a verified OBJECTS/LAYER_INDEX record with group code 360. Other retained dependencies, including graphic XDATA 1005, block the analysis. Nothing is removed.
- After audit, parse original bytes again and compare relevant graphic state; only this pristine parse is used for anchors. No external XREF resolution, no source serialization. Worker limits apply.
- These checks do not prove complete parser or visual fidelity. No drawing scale is inferred, nor room geometry, safety, engineering or professional approval. Native CAD inspection is still required.

## External fixture evidence

Exact MIT-licensed JSCAD holdout documented in `scripts/benchmark_cad_holdout.py`; run `scripts/benchmark_cad_original_analysis.py <local fixture>` to reproduce. The strict normalization benchmark still blocks because 24 IDBUFFER objects have retained references. The new distinct workflow returned the 1,117,143-byte original unchanged, surfaced 29 metadata issues and 24 retained layer-index references, compared 3,656 graphic entities, extracted 30 explicit text anchors from A-TEXT, and emitted nine standalone test inserts at the raw coordinates of nine explicitly selected duplicate labels. It emitted zero normalized bytes. On the QA machine: preview 1.998s, catalog 1.749s, proposal 1.843s, export 3.364s. No native visual test or actual architectural scale validation was performed. The external drawing and derived artifacts are not redistributed.
