# Experimental manual native change instruction and scoped verification

Native writeback is deliberately refused for many real office files. A separate
read-only literal derivative can establish source coordinates but does not show
whether a human manually applied an approved change in the next native revision.
This experimental Linux CLI and optional office operator fill that narrow gap for explicitly selected
scalar XLSX/CSV scopes using the existing hardened read-only literal parser.

```sh
python scripts/manual_literal_change.py propose original.xlsx declaration.json --output instruction.json
# Human reviews and manually edits in their usual authorized native application.
python scripts/manual_literal_change.py verify original.xlsx manually-revised.xlsx instruction.json --output observation.json
```

The declaration is one explicit `selection` (same format as
`OFFICE_LITERAL_REGISTER.md`) and one `change`, for example **synthetic only**:

```json
{
  "selection": {
    "worksheet": "Equipment", "row_ranges": [[3,4]],
    "columns": [
      {"column":"A","label":"Mark","kind":"id"},
      {"column":"B","label":"Model","kind":"literal"},
      {"column":"C","label":"Unit","kind":"unit"},
      {"column":"D","label":"Control","kind":"literal"}
    ]
  },
  "change": {
    "approved_declared": true,
    "approved_by_declared":"SYNTH-OPERATOR",
    "approval_reference_declared":"SYNTH-TEST",
    "canonical_id":"EQ-1", "local_id":"L-01",
    "field":"model", "value_label":"Model",
    "unit_binding":{"unit_label":"Unit"},
    "unit":"text", "old":"OLD-A", "new":"NEW-A"
  }
}
```

The user declaration is not authentication or professional approval. IDs and
aliases are literal tokens, not inferred. The precise value column must have
kind `literal`; one selected unit column of kind `unit` must match actual
literal source evidence (no conversions). For categorical/documentary sources
with no unit column, the explicit alternative
`"unit_binding":{"fixed_unit_declared":"text"}` is permitted, but flagged
**fixed unit user declaration, not source verified**. No fixed unit inference.

The original file is re-derived with exact explicitly supplied selection;
unique stable ID only within that selected scope, exact alias/local ID,
canonical-and-alias collision abstention, exact old value, exact original
coordinate and stored kind. The instruction binds original source/selection/
derived CSV/provenance SHAs plus human declaration and one coordinate, old/new
literal values, units, selected control count and a self-digest. It does not
modify the source; the human acts in their usual native tool. Numeric XLSX
target new values must be admitted exact numeric lexical tokens; no rounding
or conversion.

Verification re-rederives the **original** byte source and reproduces the entire
instruction semantically, then derives the explicitly supplied same-format new
revision under the exact original selection. Every selected coordinate/stored
kind must match; one exact target must change to new value and all other
selected cells (including the ID/unit) must remain exactly identical. No
fuzzy mapping or row relocation. File names may differ only for the revised
source, which has separate SHA/provenance. Formula caches/ranges, merged or
hidden cells, ambiguous IDs, wrong stored kind, shifted/absent coordinates or
changed controls abstain through the literal parser and comparisons. The result
is **selected manual change observed, review required**, not closure, payment,
authority or submission. Neither original nor revised file is written or
persisted; the CLI only creates new requested JSON, exclusive output and
bounded source/proof/resources. No server/UI/default storage expansion.

**Important boundary:** the scope was explicitly selected by an operator; no
claim about complete project ID uniqueness, headers' meaning, all unrelated
cells, source authority, files' byte fidelity, formatting, equations, merged
ranges or changes outside that scope. The synthetic positive intentionally
has merged title and formulas outside selection; the revised independent
fixture changes an outside formula and still observes the selected edit.
This is not a whole native file diff. If the user wants evidence of whole-file
preservation or professional approval, this workflow is insufficient.

## Proof / falsification
- Synthetic two independent workbook revisions (selected model token, explicit
  alias and physical unit column, seven selected control cells; formulas and
  merged title outside selection). Manual edit observed at one exact coordinate.
  Negative selected control, changed unit, alias/canonical collisions, duplicated
  ID, row shift, hidden/merged/formula cells, stored kind, false approval
  rehash, numeric incompatibility and unchanged target all refused.
- Exact real licensed CTR hardware index CSV pair from
  [OpeningDesign/CTR, pinned team attribution CC BY-SA 4.0](https://github.com/OpeningDesign/CTR/blob/8bd6f2a27715c863ff729457a2dc433de75b5005/README.md):
  prior selected 62 records × 2 columns, 124 cells. One **hypothetical
  test-only** categorical instruction bound an exact selected source cell,
  123 controls; no actual approved project change was provided. Both real
  emissions have identical values inside the selected scope despite markup
  outside. The real pair correctly **refused** hypothetical changed target
  observation. Fixed text unit marked declared, not verified from source.
  No real file modified, actual literal values or source files retained or
  redistributed. Aggregate `scripts/benchmark_results/manual_literal_ctr.json`.
  This supports manual instruction eligibility and negative replay, **not**
  real positive efficacy or time savings. Numeric footing dimensions were
  not used for hypothetical design changes.

Recommendation: evaluate as optional narrow buyer workflow if native source
writeback is unsafe and a project professional is already making literal
changes manually. Do not add more format breadth or imply universal native
fidelity without buyer validation. Existing exact native closure remains
preferred where it is admitted; the CLI and optional office operator are not default writeback.

`python scripts/benchmark_manual_literal_change.py /path/doors-before.csv /path/doors-markup.csv`
uses only exact previously pinned authorized sources and outputs aggregate
metrics. Tests `test_manual_literal_change.py` and literal parser/replay
regression suites.

A fixed unit declaration cannot bypass a unit column explicitly included in the
selected scope, even when the declared value appears equal: bind that exact
column. If no unit column is selected, the fixed unit remains an unverified
declaration, not inferred from any outside-scope cell. The local CLI rejects
nonregular inputs (including FIFOs without a writer) without blocking before
file-type validation; it creates only an exclusive new JSON output.

### Operador de oficina (opcional)

En **Cierre de cambios → Perfil reutilizable de oficina → Triage → Cambio literal manual**, obtener primero la procedencia por celda desde la derivación literal existente. El operador sigue siendo responsable de declarar la selección exacta (hoja/separador, intervalos, columnas, etiquetas, ID). Seleccionar la fuente original exacta y la procedencia JSON. Elegir la columna objetivo literal y, si existe una columna unidad seleccionada, elegirla explícitamente; sólo sin columna unidad se permite confirmar unidad fija declarada. Introducir responsable/referencia declarados, ID canónico/local, campo, anterior/nuevo y unidad; confirmar declaración. Preparar la instrucción vuelve a derivar y coteja la procedencia completa contra el original exacto, no sólo su digest. La instrucción muestra coordenada y valor; descargarla en JSON compatible con el CLI, sin editar ningún archivo.

Después de editar manualmente en la aplicación nativa autorizada y guardar por separado, seleccionar original, revisado e instrucción exacta. **Verificar cambio manual seleccionado** reproduce la instrucción y compara sus celdas objetivo/controles seleccionados. Si coincide sólo el objetivo y los controles seleccionados, se puede descargar observación JSON que liga además SHA de los bytes exactos de instrucción aportados. No se declara que fórmulas, celdas, relaciones, estilos o contenidos fuera de selección estén intactos; el ejemplo intencionalmente cambia fórmula fuera de selección y retiene el mismo resultado acotado. Ante objetivo sin cambiar, desplazamiento, control cambiado, fuente anterior distinta o alcance inseguro, se rechaza sin recibo de éxito. Nueva selección/entrada invalida resultados previos; no se guarda ni altera estado de proyecto.

Rutas aisladas específicas `/api/v1/office-format-triage/manual-instruction` (4 MiB multipart: fuente ≤1 MiB, prueba ≤2 MiB, cambio ≤16 KiB) y `/manual-observation` (3 MiB multipart: dos fuentes ≤1 MiB cada una e instrucción ≤128 KiB). El límite de salida es 256 KiB, los límites generales y escritor se mantienen, con límite de proxy correspondiente. No se ofrece aprobación, autoridad, revisión actual, documento completo/fidelidad visual ni escritura.

El smoke real de navegador usa XLSX sintético con dos fórmulas fuera de selección, instrucción exacta B3, siete controles, descarga y comparación independiente de observación; objetivo no cambiado, control modificado, fila desplazada y reemplazo mismo nombre se rechazan. No es evidencia de ahorro real.

El operador web comprueba también el esquema completo de la procedencia y su
inventario/coordenadas declaradas, el alcance y conteo de celdas, el digest
propio y la autorización explícitamente declarada del plan seleccionado; un
recibo coherentemente rehashado no puede señalar una coordenada ajena o
declarar un cambio observado entre fuentes byte por byte idénticas. Estas
comprobaciones estructurales del navegador no reemplazan el motor nativo
aislado ni prueban que una respuesta maliciosa plausible leyó el contenido.
Las dos fuentes y todos los controles seleccionados vuelven a leerse
independientemente en el trabajador real. Nada implica preservación global
ni aprobación.

Para límites observados en fuentes nativas abiertas y criterios de abstención, consulta [la evidencia negativa de elegibilidad](REAL_NATIVE_HOLDOUT_ELIGIBILITY.md).
