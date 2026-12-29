# Acceptance protocol: repeated, evidence-bound releases

This protocol measures net work to reach the same independently judged issue package and progress report. No human time, customer outcome or willingness to pay has been measured by the included fixtures.

## Reproduce the automated synthetic acceptance case

From repository root with the backend environment activated:

```sh
python scripts/pilot_acceptance.py \
  --run-demo /tmp/new-release-pilot-output \
  --effort examples/pilot-acceptance/synthetic-effort.json \
  --output /tmp/new-release-pilot-assessment.json
```

Directories/files must be new. Use `--demo-output PATH` instead to score a prior actual demo run. The script invokes the retail-MEP core pipeline (DOCX/XLSX/CSV, external PDF/DXF sheet metadata, release ledger); it scores observed proposals/issues from its emitted JSON against the independently specified synthetic ground-truth catalog. The catalog is fixture knowledge, not inferred from the product's answers. It includes clean cases and known unsupported drawing semantics. Report observed: 15/17 eligible, 9 true findings, 6 true clears, 0 eligible false positives/negatives, 100% eligible coverage. A critical outdated drawing callout remains explicitly deferred. That is a visible gap, not a detected defect or authorization to construct. The automatic quality gate is only for this eligible synthetic catalog, not the full deliverable. Variants of one source package are not independent customer projects. The timing fixture's 41.79% arithmetic result is deliberately fictional and **never** evidence of labor savings. Machine timings emitted by the demo are separate.

## Run a genuine paired pilot

1. Obtain authorized pseudonymized repeated-project inputs under documented rights and scope. Freeze each project's acceptance requirements, input source hashes, instructions, deliverable format, and due-date/reporting snapshot. Choose at least two comparable projects, including one holdout with different templates. Time two historical cases and a live shadow test when available; never reissue a live design without its professional process. No upload to unapproved third parties.
2. An independent specialist freezes opportunity IDs, expected finding/clear, exact finding category, evidence locator, criticality, and automatic eligibility *before* either arm starts. Include absent/ambiguous/stale/conflicting evidence, intact unrelated content, false status claims, unmodeled drawing findings and clean controls. For the portfolio, include freshness invalidation, missing/optional requirements, report denominators and evidence links. This catalog is manually specified: the harness does not yet automatically inspect portfolio snapshots.
3. Baseline must be the buyer's fastest existing real workflow, including scripts/macros, current BIM/CDE, templates and normal QC, not artificial manual retyping. Assisted arm may use the product + the same existing resources. Match deliverables and review scope, assign comparable operators, counterbalance arm order across cases, avoid exposing one arm's findings to the other. Disclose training and repeated setup; don't reuse a first arm's unseen results. Do not charge a generic CDE subscription in one arm only if common to both.
4. Record seven stages for every arm: initial setup/training and integration, project-specific mapping, QA/manual inspection, rework, issue resolution, controlled release/export, and portfolio reporting. Multiple person intervals are allowed. Use actual elapsed seconds of hands-on work, including specialist, support and audit work; log zero explicitly when genuinely not needed. Use non-overlapping offsets from each actor's session start; no overlap for one actor. Distinct actors can work in parallel. Record machine elapsed latency separately. If a stage is blocked, mark completion false, don't discard the failed pair. Give an equal cost-currency, labor rate and actual allocated recurring tool/support cost per arm only if buyer supplies them; unknown is null, never assumed zero. Include onboarding amortization explicitly rather than omitting it.
5. Independent specialist verifies equivalent issue-ready deliverables and actual report snapshot; label each arm's findings/clears/deferred checks, including missing or erroneous outputs. Never call an omitted check clear. Explicitly deferred critical items must be resolved and adjudicated before a completed arm is credible. Retain evidence refs, time records and adjudication locally in authorized storage.
6. Copy and fill `manual-truth-template.json`, `manual-observations-template.json`, and `manual-effort-template.json` with one object per paired pseudonymous project. Empty fields intentionally fail validation. Truth and effort project IDs must match observations and frozen scope. The JSON captures both arms against the same ground truth.

```sh
python scripts/pilot_acceptance.py --truth /authorized/truth.json \
  --observations /authorized/observations.json \
  --effort /authorized/effort.json --output /authorized/assessment.json
```

## Interpretation and decision

- Precision: correct findings / predicted findings. Recall: correct findings / eligible planted/observed findings. Wrong finding category is both FP and FN; unknown asserted finding conservatively counts FP until independent adjudication. Eligible coverage is eligible checks with definitive observations / all eligible checks, separately from eligible share of all scoped checks. Deferred is not successful. Silent critical misses (including out-of-scope missed critical without explicit deferral) and critical unresolved checks are separately reported. No result on zero denominators.
- Time: paired net person-seconds saved from actual completed arms only; incomplete pairs remain visible and invalidate provisional acceptance. Report per-stage and per-project results, first setup and subsequent reuse, not a single pooled mean alone. Currency is user-supplied; net value compares actual labor and allocated recurring costs where complete. Missing rates/costs stay null. Do not monetize theoretical freed time as cash unless buyer knows marginal cost or demonstrable extra capacity.
- Provisional engineering acceptance: at least two complete pairs, each arm's catalog precision/recall perfect (strict for this tiny initial pilot), >=80% eligible observation coverage, zero critical unresolved across both arms, >=50% paired net person-time reduction. This is a falsification threshold, not a validated market claim. Inspect the in-scope eligibility share as well; if the product covers only a tiny part of real work, no amount of eligible accuracy wins. Demand evidence from both repeat projects, consistent results over time, actual paid pilot and retained use. The harness deliberately emits `commercial_validation: false` even when technical thresholds pass.

Absolute kill conditions: unsafe overwrite or false status/approval; unresolvable critical silent miss; comparable incumbent/script reaches equivalent result as fast; support/setup costs consume recurring savings; no paid, recurring usage. Record buyer's actual payment and recurrence separately using authorized records. No contacts, payment or pilot claims are produced by this script.

For a prospective office-run trial with CSV capture, all-required-artifact denominator,
separate automatic/final observations and seller effort, use the [local operator kit](operator/README.md).
No completed customer logs belong in this repository.
