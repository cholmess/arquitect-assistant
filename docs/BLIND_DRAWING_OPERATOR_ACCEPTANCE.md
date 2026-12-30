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
