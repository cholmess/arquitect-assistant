# Independent source-only drawing operator: fourth holdout

## Frozen request

The author of this fictional fixture was not given the compiler implementation or a prepared order. A different task was executed using the documented operator commands. The input consisted of one independently authored mixed IFC4, a native editable A3 DXF stationery file, and a written operator brief. The expected outputs and rejection criteria were frozen before the attempt. No private customer files, raw test artifacts or derived drawings are distributed here.

The brief requested two native drawings from the same authoritative model: an architectural cut and an equipment projection, at explicitly stated level, cut/band, paper, scale, sheet IDs and revision. The stationery contained an editable titleblock with six declared fields, external paper-space border/grid and static text, plus an explicitly nonprinting guide. One separate ambiguous storey name had two distinct authored elevations; guessing was prohibited. The actual source passed an independent IFC schema check and supported 16 shaped objects; the DXF audit reported no errors or repairs. These checks do not establish technical suitability or engineering completeness.

## Result: **0 of 2 requested drawings**

| Step | Observed result |
| --- | --- |
| Read-only source/template inventory | Three explicit storey identities observed, including two same-name storeys at different elevations; title block detected. |
| Missing or name-only level selection | Correctly refused; required exact GUID, STEP identity and plane declarations. |
| Two requested view roles from a single mixed authored IFC | Rejected: current work-order mode allows a single discipline assignment per exact source. Duplicating the same source under another filename would not be legitimate independent evidence. |
| Faithfully bounded architectural subset (diagnostic only) | No candidate: first unsupported explicit paper-format field binding; after a diagnostic omission (not an acceptable deliverable), block-only mode rejected the text/attribute-only block. |
| Flat-layout diagnostic | Detected the selected paper region but could not preserve the separate editable attribute block and external border/grid together. |
| Final output | No candidate order, no plan, execution, ZIP, PDF or DXF from the attempted scope. All originals remained hash-identical. No technical approval or inferred role. |

The operator spent about 67 seconds of active agent-operation wall time (about 20 seconds in command subprocesses) including reading and diagnostics. This is neither human time, a timed architectural comparison, nor an ROI measurement. Zero artifacts is a real failure to meet the brief, not a successful production run merely because abstention was safe.

## Implications for product scope

- A conventional native sheet may combine editable block attributes and separately authored paper-space border/grid. A viable extension must require exact explicit selections, preserve editable native attributes and paper geometry, distinguish a nonprinting guide, re-read both native/PDF artifacts, and retain the draft disclosure. It must not silently omit elements or coerce a template into a different mode.
- One IFC may be the authoritative mixed model for several **explicit views**. A supported extension would distinguish view scope from source identity, bind each included/excluded authored class or object to exact source evidence, and require explicit plane/role choices. Multiple filtered exports from the author are a different legitimate path only if they are actual new declared sources; relabeling duplicate source bytes is not a solution.
- A normal paper-format label such as A3 is not a professional signature or approval. Supporting it still requires an explicit field binding to the actual declared sheet format; it cannot be inherited arbitrarily from the source field.

Re-run the same unchanged frozen brief after both blocking capabilities are genuinely available. A narrower successful diagnostic must be labeled as a subset, not as passing the original two-drawing request. Preserve rejection of ambiguous storeys and originals in every run. Commercial demand, office file prevalence, drafting quality, and time savings remain unverified.

## Independent rerun after exact mixed-source and combined-stationery support

A separate operator reran the **same frozen originals, brief and acceptance
criteria**, using the documented CLIs without implementation or prepared
author configuration. This was an independent rerun by the original
fictional-input author, not a new human/customer blind test. The earlier 0/2
result is retained above, not revised.

**2/2 native draft pairs generated and independently checked; partial
office acceptance.** For the architectural section the operator explicitly
declared eight intersecting source occurrences, excluding the slab at the
declaration stage. All eight matched the frozen independent rectangles,
perimeters and opening gaps, with 64 source-tagged model lines. The earlier
engineering test selected nine and reported a slab omission; the
denominators differ. The equipment projection explicitly selected three
authored occurrences (12 segments) and separately selected the eight
architecture context occurrences (64 segments), 76 lines total. No
upper-storey or extra shapes, inferred networks, or duplicate source.
Actual DXF audits had zero errors. Both PDF pages were visually inspected
and the native viewport and physical extent independently measured;
1:50 A3 R0, six exact editable attributes each, exact original border/grid
and static text coordinates, explicit nonprinting guide exclusion, visible
documentary draft warning. The native sheet layout and block organization
are reconstructed, not byte-identical to the stationery original.

The ambiguous same-name storey request remained refused without generating
either level. All four original source/instruction hashes remained
unchanged. The exact private output archive was 22,119 bytes, with four
native PDF/DXF artifacts, 140 tagged line occurrences, and separately
verified received-documentary-review-required receipt. No professional
approval, authenticated author, technical design, physical plot equivalence,
or issue/submission.

**Outstanding:** the three authored human-readable equipment Tag strings
were independently linked to the output source GUID/STEP and geometry, but
were not yet printed as visible labels in either draft. The brief requires
original IDs when they exist; hence the result is partial, not full office
acceptance. The operator spent 179 seconds of active synthetic agent-operation
wall time including reading and diagnostics, not a measured human task or
comparative ROI. The main avoidable friction was generic paper reserve
envelope refusal (three attempts); exact missing-choice paths helped but
the documented two-confirmation flow requires several JSON artifacts.
Prioritized follow-ups are explicit source-bound literal tag annotations and
clearer field/handle-specific layout diagnostics, never automatic relocation
or approval. The raw sources, artifacts and acceptance oracle remain private.
