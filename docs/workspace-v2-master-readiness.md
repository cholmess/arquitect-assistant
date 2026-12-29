# Coordinación documental V2 por proyecto y portafolio

The V2 workspace adds a **Coordinación documental V2** read-only panel above the legacy portfolio reporting, and the same panel scoped to the selected project in its report tab. It consumes only the already verified local V2 controller snapshot and replayed extension journals. V1 reporting, checklist states, reviewed-required percentage and existing export are unchanged. If the local V2 key changes externally, current coordination metrics and export are withheld until a validated reload; the visible older base is not represented as current.

## Signals

* Graph preparation = current linked documents prepared / linked documents, based on the explicit dependency graph and its exact recursive fingerprints and confirmations. Missing graph ≠ complete or independent. Root blockers and affected downstream counts remain distinct from generic checklist blockers.
* A milestone's current preparation, presentation and external-decision declaration require both the existing snapshot/revision/evidence check and the V2 event history cursor. The shared helper is used by both milestone details and master panel; missing cursor fails closed. Historical declaration freshness, a conditional/nonaccepted decision, and a current declared external acceptance are separate. Current declared acceptance is not authenticated approval.
* A declared contractual date is flagged as past **without current recorded presentation**, not an invented deadline for approval or a payment milestone. Dependency due-date inversions create an explicit calendar/order review action, but do not change documentary readiness.
* Archived projects are excluded from the actionable master roll-up and counts. Unknown dates remain unknown. No physical progress, critical path, duration, compliance, value-earned or professional approval is inferred.

## Action links and exports

The queue sorts actual overdue documentary actions first, then known declared dates and downstream graph impact. An action targets exact project ID + creation timestamp and the dependencies or contractual milestone tab, with focus on the specific prerequisite/document or milestone. Opening another active project uses the existing validated local selection CAS; same-project navigation does not write. This changes only selection metadata, never a review, deadline, extension history or evidence. In conflict/read-only situations the report is withheld or consultation-only.

The master HTML export labels itself coordination V2, lists exact projects, linked counts, contractual milestones, stale/current states, dates, owner roles and action IDs. It does not replace or silently extend the original v1/portfolio HTML report. It excludes archived projects and source bytes, escapes user-provided text, and does not write localStorage.

## Verification

`workspaceV2ReadinessModel.test.js` uses the actual cross-runtime V2 fixture (two projects including retail route confirmation). It verifies distinct counts, revoked history-bound acceptance, missing cursor fail-closed, declared date inversion action, archive exclusion, exact action IDs, HTML escaping and no source mutation.

`scripts/smoke_workspace_v2_master_readiness.py` drives the actual production React workspace in Chromium: two active projects, stale upstream graph, new real evidence bytes revoking a prior milestone declaration, direct item and milestone focus, per-project report, archived exclusion, 390px viewport, report/export without storage writes, and external raw-key conflict hiding stale metrics and disabling export. The synthetic clock is explicit and only used for date testing.
