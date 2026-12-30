# First-stroke outline clearance — explicit manual PDF v3 opt-in

The current strict-native-literal/v2 issue gate and PDF-change-proof remain
unchanged. A conservative prior-stroke bounding-box check abstains on
native title text enclosed by a rectangular frame stroke, even if all glyphs
are well inside the unstroked interior. This research helper is separate
and used only by the explicitly selected manual/API v3 gate policy; it is
not the default, a standalone PDF-change proof extension, or approval.
See `PDF_IDENTITY_GATE_POLICY.md` for the exact configuration and replay
contract.

The actual four independent fictional native AR/electrical/sanitary/HVAC
drafts used the same generated neutral block. Native verification checked
each source-tagged drawing and PDF stationery. The strict external title
gate correctly reported its own conservative limitation. For all eight
actual native sheet code/revision fields the experimental proof admitted
only the exact first outline stroke (width 0.708661 pt, minimum full
glyph-envelope clearance 8.504028 pt > 7.58661 pt required). No original
PDF/DXF or receipt changed; old v2 still abstained on all eight. This is
narrow documentary field evidence, not visual/print equivalence,
engineering review, source authentication, gate readiness or issue.

## Narrow guard

The first raw page stream must be exactly one isolated q/Q stroke-only
device-RGB rectangle, either a rectangle operator or closed axis-aligned
four-line path, with explicit bounded width and no additional operators.
The page must follow the existing native plain-page single-page resource
profile, identity-scale Y-flip, no rotation/crop/UserUnit, annotation,
group, XObject or inherited extra resources. Exact ordered unique raw
Contents generation-zero refs must match parser refs, every stream must have exactly Length / optional FlateDecode, no external
file, optional-content, alternate filter or decode-parameter dictionary,
bounded raw (16 MiB aggregate, first 4 KiB) and bounded exact inflation
(32 MiB aggregate, first 4 KiB), with no trailing compressed bytes or
binary content. Repaired and encrypted documents abstain.
The first observed paint operation must be stroke-path seqno zero
and exactly one matching level-zero stroke-only drawing with default
cap/join, solid stroke, opacity, color/width and decoded rect/corners
consistent with raw transformed points. No proof for a later or complex
path, unknown state, fill, inner line, curve, clip, dash, transforms,
mask, or ambiguity. The entire selected word/span/glyph envelope,
not only text origin, must be strictly inside the outline with minimum
edge distance > 10×stroke width + 0.5 pt. This intentionally overbounds
the default miter reach and numerical tolerance. Every other prior and
later paint operation and existing strict annotation/font/glyph/raster,
clip/group/fill checks still applies. No stroke content is removed or
rewritten, only a research-local in-memory classification of seqno0.

Actual old retail crossing text remained blocked. Permanent tests include
a fresh existing native two-source output, synthetic direct outlines and
adversarial thick/crossing/interior/fill/transform/dash/cap/join/curve/
clip/group/rotation/duplicate-content/later-cover/prior-cross/crop/UserUnit.
The generic strict reader still produces its original result on identical
bytes. If independently reviewed, a distinct explicitly opted-in policy
version is needed to preserve historic gate replay. The separate DXF
per-sheet block selection does not itself solve PDF visibility; it must
remain exact and separately reviewed. Do not mount or substitute this
helper for existing field/gate proof pending explicit integration and QA.

## Raw structural preflight before any v3 renderer access

The separate `admit_pdf_page(doc, one_based_page)` checks internal page
content stream references/dictionaries and bounded exact raw inflation
before any text, trace, drawing or raster decoder call. It permits a
regular direct single content-stream reference or ordered array, including
ordinary clean multipage PDFs with no outline, and does not require the
native plain resource profile or a rectangle. Existing strict field checks
must still run after admission; a positive admission proves neither content
semantics nor visibility. The narrower first-outline exemption independently
repeats admission with its stricter first-stream limits and ASCII profile.
A valid compressed filter array is intentionally refused; plaintext falsely
labelled with a FlateDecode array is also refused before the renderer can
decode it. This matters because malformed external/filter streams may affect
native parser/teardown behavior; no general hostile-PDF parser claim.
