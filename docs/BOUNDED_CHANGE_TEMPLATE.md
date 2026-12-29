# Optional bounded documentary change

Select **Cambio documental acotado** when creating a project for one declared substitution, change or limited reissue. The existing technical-delivery template remains the default. This is a documentary inventory, not a legal procedure, automatic applicability decision or authorization to change technical design.

Six required starting items:

1. **Alcance y autorización del cambio** — declared decision, responsible professional, exact scope and reference.
2. **Registro vigente de fuentes afectadas** — current roles, files, document and revision identity; register of sheets when applicable.
3. **Cierre de registros afectados** — conditional, declare relevant schedule/cost/specification roles.
4. **Control de metadatos de láminas afectadas** — conditional, where drawings are affected; title metadata is not drawing-content review.
5. **Expediente exacto del cambio** — conditional, where the declared case combines closure and affected sheets; attach exact ledger receipt here.
6. **Revisión profesional del contenido afectado** — separate human decision and evidence, always initially required.

All six start missing. The three conditional required items stay in the denominator until an explicit applicability/N/A decision; justified N/A adjusts the denominator. Receiving a ledger does not confirm applicability, review content, record submission or change another item. Use the existing editable fields, add requirements or expand a discipline if the case warrants it. A blank project is not an approval, so no legal-route confirmation flow is invoked by selecting this template.

The canonical frontend-generated Python V1 seed and existing V2 replay use the exact same rows. Previous templates and their discipline rows are unchanged; only two additional generic discipline seeds (architecture and authority, newly addable from a coordination-only base) are generated. Historic seed hash tests remain pinned to historic contents.

Acceptance: `LEDGER_DOSSIER_BOUNDED_CHANGE=1 CHROMIUM_PATH=... python scripts/smoke_ledger_dossier.py`; repeat with `LEDGER_DOSSIER_V2=1`. Actual first-use creation, real synthetic closure/gate/ledger/session, received-only exact ledger attachment to the designated item, separate missing human review, six required with three conditional pending; explicit applicability leaves received status and reduces pending to two. Verified dashboard denominator, archive, exact metadata export and fresh V1 import/V2 restore on mobile. Existing V2 held-Web-Lock/stale-CAS check also exercises the new template. Unit and cross-runtime tests verify justified N/A changes denominator, old template compatibility, forged omission rejected and no auto-review/presentation. No customer source files or approval.
