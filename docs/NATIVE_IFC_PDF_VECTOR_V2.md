# Versioned native direct IFC PDF line fidelity

The actual Aalseth paired holdout exposed lost/changed PDF line occurrences
on all six ordinary direct native IFC sheets. This scoped fix affects only
native office direct IFC compilation without an overlay. Existing geometry,
source caps, levels, native titleblock, viewport, paper, labels and DXF
content identity are unchanged. The shared non-native/overlay/contract and
dedicated geometry PDF renderers retain their existing serialization.

## New output

The direct native renderer explicitly serializes separate PDF move/line
commands with eight decimal places in PDF points, avoiding the legacy
PyMuPDF Shape six-significant-digit path serialization. It does not close
paths, round the IFC geometry or collapse repeated lines. Model strokes
are appended to the existing approved native frame and text stream.

The generated DXF and PDF are independently re-read before the compiler
returns a package. The verifier projects actual DXF model-space line
endpoints through the exact native viewport, compares PDF line occurrence
multiplicities and segment endpoints per drawing discipline at **0.002
PDF point** tolerance, and refuses on mismatch, non-model vector paths in
the viewport, or resource limit. Nonzero segments cannot be replaced by
zero-length paths, even within tolerance. DXF native layer visibility,
transparency and line appearance are rechecked; PDF model stroke cap/join
and optional layer declarations must match the emitted default. Exact
coincident multiplicities use constant-time lookup rather than a dense
neighbor scan; nonexact matching remains conservative and bounded at
2 million candidate comparisons and 20 million bucket probes. The
250,000-line source limit is unchanged. Existing native titleblock verification
is separate; labels remain text. This is endpoint evidence, not pixel
visibility, print/CTB fidelity, geometric design or professional approval.

Generated direct native package has top-level `native_pdf_emission_policy`
`native-ifc-pdf-vector-emission/v2` and each generated sheet's
`native_pdf_emission` record identifies version, line count, tolerance,
endpoint recheck and explicit lack of pixel verification. The marker does
not alter the geometric `content_sha256` or DXF canonical model evidence.

## Historical packages and reissue

A previously generated issue with no marker is legacy and not granted
v2 proof. Existing exact prior-source/DXF geometry/titleblock checks
continue. Unchanged historical artifacts are copied verbatim, not
regenerated solely because the PDF writer changed. On reissue the output
marks such copied sheets explicitly as `legacy-shape-v1` with endpoint
multiset verification false. A regenerated or added sheet must have v2
proof. The new manifest policy distinguishes this mixed historical
archive from initial v2-only emission. For v2 prior sheets, the isolated
existing CAD verification worker re-reads actual prior DXF and PDF and
requires its proof to reproduce; a resealed changed PDF cannot pass based
only on the file hash and marker. No retrospective v2 proof is asserted
for a legacy sheet, no archive/source authenticity and no auto approval.

Tests: tiny and duplicate path native readback; collapsed-zero paths and
changed stroke cap/join or transparent native layers refuse; dense 3,000
exact segments in one tolerance cell no longer hit the comparison cap;
synthetic 22,331 nonexact lines with reversed near-vertical endpoint order
matched in ~2.05 s locally (not licensed source or end-to-end latency); deliberately mismatched
line counts/endpoints fail; corrupted v2 PDF with updated raw file hash
refuses prior source replay; legacy copied bytes and explicit old marker
preserved over a new reissue, with next generation using v2; prior source
and titleblock regressions. See real A/B holdout aggregate separately.

## Actual licensed A/B rerun after fix

Same exact OpeningDesign Aalseth Residence IFC inputs, three predeclared
architectural sections and synthetic native A3 stationery as the failed
baseline. Both issue and actual confirmed reissue completed. Independent
DXF-to-PDF endpoint/multiplicity oracle (separate 2D bin matching, 0.02pt
threshold) now passed **all six native sheets**, 22,331/22,331 line
occurrences, zero unmatched, worst endpoint deviation 4.59e-5 PDF pt.
The product independently enforced the tighter 0.002pt threshold on
all generated sheets and prior v2 source replay.

| Section | A DXF/PDF/matched | B DXF/PDF/matched |
|---|---:|---:|
| BASEMENT | 3417 / 3417 / 3417 | 3398 / 3398 / 3398 |
| LR | 4976 / 4976 / 4976 | 4934 / 4934 / 4934 |
| 2ND FLOOR | 2803 / 2803 / 2803 | 2803 / 2803 / 2803 |

First issue 35.32s, review preview54.25s, confirmed export62.54s; ZIP
422,161/425,684 bytes. Prior/current exact source hashes and every line's
actual source GUID/STEP/class rechecked. All three sheets actually changed,
so this real scope had zero copy opportunities: selective unchanged-byte
preservation remains established by synthetic/legacy-regression cases,
not fabricated from this holdout. No source change or cap relaxation.
Independent aggregate `scripts/benchmark_results/real_native_ifc_reissue_v2.json`;
this licensed A/B run predates the additional zero/appearance/probe guards.
The added guards passed synthetic native and prior-reissue tests; no new
licensed A/B execution or claim of final unchanged real-source throughput.
failed before-fix aggregate remains separate as a regression baseline.
No real office titleblock, visual plot, geometry validity, safety or
professional approval claim. No raw source or output publication.

## Before confirming a reissue

The versioned `native_pdf_review_policy=native-ifc-pdf-vector-review/v1`
is additive to `native-ifc-reissue/v1`. Each action now declares the
prior PDF emission schema and endpoint status, and, for active sheets,
the expected after-action schema and endpoint status. In particular:

- Legacy prior and copied PDF: `legacy_unverified` →
  `legacy_copy_unverified`. Exact historical bytes and provenance retained;
  no retrospective endpoint proof is inferred.
- Current v2 prior and copied PDF: `prior_v2_rechecked` →
  `v2_prior_rechecked_copy`. The exact prior pair was re-read in the
  isolated worker during this preview; copying is not pixel verification.
- Added/regenerated PDF: `v2_check_required_on_generation`. Preview has
  not generated this file or established its resulting endpoint proof.
  Actual output must carry the v2 marker and pass generation verification.
- Retired sheet: a before status only.

The UI discloses these per-sheet statuses before the confirmation button.
The prior inventory's schema is declared metadata only until source replay.
The browser checks the current report digest and its status consistency
with the prior sheet inventory. New review records bind these statuses in
confirmation SHA and require the after schema to match the actual archive
sheet marker. Historical report/schema readback remains supported without
upgrading evidence; inconsistent presence, status, or marker changes are
refused. A coherently replaced or stripped history is not authenticated:
no predecessor signatures or external archive authority are established.
A historical marker must remain unverified, never be treated as full PDF
visibility, plotting identity, engineering verification, or approval.

Independent compatibility QA can use `scripts/qa_native_pdf_version_compat.py`
and `scripts/qa_native_pdf_review_browser.py` with a directory of actual
synthetic artifacts generated on an explicitly retained pre-v2 checkout.
The directory must contain `native-prior.zip`, exact `template.dxf`,
`native-config.json`, IFC members referenced by that config, and, for
contract regression, `contract-prior.zip`, `contract-delta.zip`,
`contract-b.json`, `contract-full.zip`. Optionally include a true previous
`native-legacy-reissue.zip` from the same pre-v2 source and template.
Use the old synthetic `test_native_ifc_compiler.fixture`, native reissue
preview/export (change plumbing revision to R2), and `benchmark_all_discipline_contract.spec`
(change L1 electrical path and L2 residue label under revision B). These
are private temporary QA artifacts, not bundled product fixtures. Tested
actual pre-v2 legacy → mixed → v2; all retained DXF/PDF bytes and origin
fields exact, v2 endpoint counts 8/12 with independent actual-viewport
projection error below 0.000024 pt; standalone archived 20-sheet contract
replay retained all 40 drawing bytes exactly. No source files published.

### Numeric JSON roundtrip of an archived config

A true pre-v2 synthetic archive created by a Python caller retained `0.0`
and `3.0` for band limits. Browsers lose those lexical distinctions when
reading and submitting JSON; the former native reissue content signature
would incorrectly classify an unchanged sheet as changed. The native
reissue orchestrator alone now preserves the archived representation of
finite, numerically equal integer/float values in the submitted config.
No tolerance, boolean conversion, geometry rounding, string conversion,
changed value, source rewrite or global signature version change occurs.
The exact prior template recipe still has to match (canonical digest after
the equal-number preservation); actual template and prior IFC SHA checks
remain unchanged. Export renders the same normalized config that was
confirmed during preview. Changed level numbers continue to require an
explicit new revision when the sheet signature changes. Historical files
and archived metadata are not rewritten; retained drawings are exact bytes.

### Rerun del conjunto final de guardas

Después de la corrección de representaciones numéricas, preservación de
orden de dibujo y endurecimiento del verificador (multiplicidad exacta,
extremos no colapsados, límites de coincidencias y apariencia nativa),
se repitió una sola vez el experimento completo de las dos fuentes
Aalseth licenciadas, sin alterar originales. En las seis láminas se
reprodujeron **22.331 de 22.331** ocurrencias de trazos tanto en DXF
como en PDF; ninguna sin correspondencia, máximo error de extremo
4,59·10⁻⁵ puntos. El manifiesto conservó los SHA exactos de ambas fuentes.
Las tres láminas cambiaron realmente; no hubo miembros históricos elegibles
para copia en ese caso (la conservación selectiva se probó por separado
en los archivos sintéticos históricos). Tiempo observado en entorno
compartido: primera compilación 36,11 s, previsualización 59,94 s y
exportación 70,80 s. Son tiempos de proceso, no ahorro humano ni SLA.
Resultado agregado: `scripts/benchmark_results/real_native_ifc_reissue_v2_final.json`.
