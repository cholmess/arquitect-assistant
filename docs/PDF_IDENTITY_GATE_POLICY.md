# Strict PDF sheet identity policy v2

The external PDF/DXF metadata gate now uses the same fail-closed native
literal field readback as approved PDF change-field proof, with the existing
title token/prefix validation. This closes a concrete false-green: a PDF
could render revision A (or sheet A101) while a custom ToUnicode map causes
native extraction to yield B (or B101). The earlier gate could return
`document_metadata_verified` because it checked extracted tokens and some
paint/traces but not the font encoding or exact glyph evidence.

New results retain the existing gate status vocabulary and report hash,
but explicitly carry `pdf_identity_policy: "strict-native-literal/v2"`.
A field can be `observed` only after token/box, same-line and complete-token,
unique native glyph evidence, strict nonembedded Type1 Base14 WinAnsi
dictionary, conservative paint/clip/group/contrast/annotation checks and a
bounded negative raster contrast check. Uncertainty yields an explicit
review-required status/detail, not guessed metadata. Encrypted/repaired PDFs
also abstain. No OCR fallback or broader text search. The visibility string
is now `strict_native_literal_glyph_font_paint_raster_checks_not_render_proof`
for gate-observed PDF fields only; the separate approved-change proof protocol
and its default helper arguments are unchanged.

A current release ledger build requires that policy and per-field marker in
the gate receipt; pre-v2 receipts cannot be silently promoted, even if an
unchanged historical receipt is reserialized. The new ledger records
`gate_pdf_identity_policy`. Re-inspect and re-run the gate with exact original
PDF/DXF and authoritative register/bindings, then rebuild a new ledger.
The receipt inspector can still read coherent legacy gate/ledger JSON as
`historical_pdf_identity_policy_review_required`: the original embedded
digest remains unchanged, original status is identified as historical, and
the dialog warns to repeat the strict control. It can only attach historical
evidence as received, not as reviewed or approved. Pre-existing structurally
invalid receipts remain invalid. Self-digests are not authentication; the
ledger does not have original drawing bytes, so even a current policy marker
in an externally forged JSON is not cryptographic proof of authorship or
that someone actually invoked the verifier. New verification starts from
original source bytes, not by editing receipt markers.

The gate checks declared sheet code/revision metadata only. Specialist
discipline or role is **declared in the register**, not observed or authenticated
in the PDF. It cannot establish that CAD and PDF are the same drawing,
engineering correctness, full visible content, change completeness,
professional approval or release authorization. Embedded/custom CAD fonts,
busy title graphics, raster scans or unusual rendering can reduce automatic
coverage and require human review; do not lower the thresholds to make a
document green.

## Validation

Reproduced actual ToUnicode visible-old/extracted-new spoof for code and
revision (pixels identical to visible-old before injection); strict gate
returns review-required with `font_encoding_unverified` and no value.
Added actual PDF masked/clip/prior-obstruction/tiny/horizontally compressed
text, optional content and link appearance cases. Historical receipt tests
verify old gate cannot build a new ledger, adding only the policy marker
does not upgrade it, and old gate/ledger inspection remains historical with
no approval. Existing strict field proof, issue gate, ledger and receipt
inspection tests passed. Exact bundled synthetic retail fixture unchanged:
3 independently verified tabular values, 2 current metadata links, 0
drawing content reviewed, human drawing review required; stale revision,
ambiguous title block and conflicting tabular role still block. No source
fixture bytes changed; newly generated receipt hashes intentionally change
with verification policy. Existing CI smoke scripts assert the new gate and
ledger marker and historical warning.

This correction is a safety fix, not evidence of broad office PDF coverage.
An updated documentary holdout benchmark will separately measure abstention
and candidate OCR coverage on exact licensed external sources; no professional
or commercial generalization follows from this synthetic regression suite.

## Explicit per-sheet native DXF block selections (standalone control / API)

The existing global selector and five-column CSV remain the default. Their
valid v2 receipts and exact-source replay are unchanged. Native PDF v2
visibility checks are unchanged in either mode.

For packages with different declared title-block names per layout, the
existing verification endpoint accepts a separate opt-in config replacing
`dxf_block` with `"dxf_selector_policy": "per-sheet-exact/v1"`; the other six
PDF and attribute config fields remain identical. Use exactly the CSV
columns `sheet_id,pdf_file,pdf_page,dxf_file,dxf_layout,dxf_block`.
When a DXF is bound, explicitly declare its literal block name in its own
row (1–80 characters, ASCII letters/digits/underscore/dot/hyphen/space,
beginning with letter/digit/underscore, no leading/trailing space; no
wildcard). When no DXF is bound, leave block and layout blank. Mixed
global/row mode, guessing, fallback, anonymous or pattern selectors are
not accepted. Block names are matched case-insensitively as DXF identifiers;
the selected layout still must contain exactly one supported visible INSERT
with the configured unique identity/revision attributes. Repeated names in
distinct layouts can be legitimate; one layout cannot bind to two sheets.

The report hashes already bind the exact config and original CSV bytes.
The receipt inspector and ledger check row-selected block evidence against
the embedded CSV; exact-source replay rereads the same originals. Additional
unbound paper layouts and Model layouts with a declared block name or a
configured title tag are inventoried conservatively, not auto-selected.
No CAD-only metadata observation can pass a sheet lacking independent valid
PDF fields, and no metadata gate approves technical design or release.

The standalone browser control at `/control-entrega` exposes the opt-in
per-sheet selector through the exact six-column CSV described above,
with explicit operator confirmation of the table and current sources. The
guided binding table, candidate scan, release-session handoff and portable
title profile/config exports remain global-only. The advanced mode must not
reduce a per-sheet selector to a global name or promote a result into a session.

## Optional first-outline clearance (standalone control / API, PDF identity v3)

The default remains byte-for-byte `strict-native-literal/v2`: omit the
`pdf_identity_policy` config key. To explicitly select the new narrow
identity check, add `"pdf_identity_policy":
"strict-native-literal-first-outline/v3"` to an otherwise exact global or
per-sheet CAD selector config. The report and source replay disclose that
same policy; explicit v2, unknown policy, mixed receipt/config policy, and
pre-v2/selector mixtures are refused. No automatic fallback or policy
upgrade. Standalone PDF change-field proof is unchanged.

V3 first admits bounded exact internal content-stream storage before native
text/trace/paint extraction, then performs the complete existing v2 field read.
Unsupported dictionaries, external streams or invalid compressed storage yield
page-level review required, not a renderer fallback. Only the
`visibility_unverified/background_stroke_unverified` abstention can invoke
the hardened initial-outline witness. It must prove one exact internally
stored initial stroke-only rectangular path, disjoint from the complete
glyph envelope by a conservative strict clearance, with supported page,
content stream, transform, paint and resource declarations. All other
original checks (including later paint, annotations, glyph/font encoding,
clips/groups, raster contrast, and existing worker bounds) remain in force.
Uncertainty retains abstention. Raw storage admission operates before text extraction; first-outline witness
caps remain after extraction. Native PDF opening and xref inspection still
run under the existing isolated worker. This is not a hostile PDF ingestion
sandbox or a promise that the native parser can safely open every file.

Clean baseline fields retain their original marker. A field only observed
with the outline witness carries `experimental_first_outline_nonintersecting_not_render_proof`
and the versioned `outline_witness`: initial stroke index, rectangle,
whole-glyph envelope, width, minimum/required clearance, and
`rendered_visibility_proven: false`. The receipt/ledger check internal
geometry and marker consistency, while exact-source replay rereads the
original PDF/DXF bytes and reproduces the report. Neither proves rendered
visibility, engineering correctness, content equivalence, issue readiness,
or professional approval. V3 initially is supported only by the existing
manual API/CSV paths; browser guided control, release/session exports,
candidate scan and portable profile/agent config paths remain v2-only and
refuse unsupported v3 rather than silently downgrading it.
