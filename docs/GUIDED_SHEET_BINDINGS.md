# Guided sheet bindings

The external gate still requires an authoritative sheet register, explicit page/layout mappings, exact PDF/DXF sources and native-literal field verification. The optional guided table replaces the external CSV authoring step, not any human mapping decision. Manual CSV upload and existing blank template download remain available.

1. Select the register CSV and explicitly read expected codes.
2. Select exact PDF/DXF files. Open the guided table (initially blank, no inferred filename match).
3. For each expected sheet, declare PDF filename + positive page and DXF filename + literal layout. Use the existing exact DXF inventory endpoint if desired; only observed literal names for that same File object become choices. Blank pairs remain unresolved and the gate reports them as pending. Partial pairs and duplicate page/layout links are rejected.
4. Confirm the table; optionally compute SHA-256 of selected original bytes. The register SHA is always checked against the server's read result before the generated CSV is published. Extra hashes are displayed, not used to amend the register. The generated File has the same five-column UTF-8 CSV contract, safe cell encoding and exact source names. No external spreadsheet work, no automatic matching or approval.
5. Set title fields and execute the existing strict gate. It independently validates/registers source hashes, identity, revision, and full inventory. The normal session handoff still uses the exact current report and register.

Changing source selection, even to the same filename, invalidates the generated binding and inventory; editing an active guided draft invalidates the binding, prior report and retained gate receipt. Async preparation checks current configuration epoch, mounted table, and session ticket. Manual CSV precedence remains explicit. No source-byte storage or remote changes.

Tested by `scripts/smoke_sheet_binding_table.py` against the actual production build/backend using two synthetic sheets with literal CAD layouts. Incomplete table produces pending status, duplicate page blocked, complete generated CSV bytes and hash equal the existing fixture exactly, actual source hashes and session retention verify, same-name changed source clears bindings/report/session, mobile no overflow. Existing manual/native receipt and demo session workflows remain verified. Jest also covers quoting, formula-like names/layouts, exact File identity and stale async hash completion.

### Revocación y declaraciones contradictorias

Desmarcar la confirmación explícita después de generar el CSV revoca ese
vínculo activo, el resultado de control anterior y su entrega conservada
en sesión; se requiere volver a confirmar y verificar. Una inspección de
layout que invalida la selección literal también descarta su CSV.

En el expediente de cambio, cada fila sin lámina significa pendiente. Una
fila pendiente y otra vinculada al mismo cambio no se combinan ni se toma
la última: se rechazan como contradictorias. Al rellenar una plantilla
manual debe reemplazarse la fila pendiente, no agregarle un vínculo sin
quitarla. El límite de 1.000 filas cuenta también las declaraciones
pendientes. Un cambio solamente pendiente sigue bloqueando el expediente;
varias láminas distintas explícitas para un mismo cambio son válidas. El
resultado conciliado sigue exigiendo revisión humana, no aprobación.
