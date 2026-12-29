# First native mapping: guided structure and literal aliases

In **Cierre de cambios**, first declare the change and its required roles.
Upload the source explicitly for a role. The optional **Elegir encabezados o
tags observados** action uses the existing bounded read-only office format
triage on those exact bytes (up to 1 MiB). CSV requires an explicit delimiter.
For XLSX choose an observed visible worksheet and a literal header-row number.
For DOCX choose a direct table and row; for supported DXF choose a layout and
attributed block. No worksheet, row, role, stable ID, value field, unit or
alias is guessed.

Read labels; the browser checks source SHA-256 and size against the result.
Ambiguous, nonliteral, incomplete or unsupported header/tag scope is refused.
The explicit **Leer etiquetas y elegir campos** action declares the locator; after a valid read the role mapping controls directly offer exact observed label choices, without redundant confirmation. Short lists use one-click radio selectors; longer lists use dropdowns. No field selection is made automatically. The selected locator is
locked while guided. Changing scope, or replacing the file even with the
same name, invalidates that guidance and clears guided mappings/aliases.
The manual/import workflow remains available, including for sources outside
the triage bounds. The inspection only proves observed labels, never safe
writeability or professional approval; exact closure preview/export must
still verify source structure, ID values, alias and unit agreement, approved
contract and proposal-specific confirmation. No raw sources or guide
inventory are persisted by this UI.

For each required role, optional alias inputs are keyed by the exact
declared canonical IDs (empty means canonical ID). Local literal IDs are
not inferred from the source. The advanced JSON editor remains available;
duplicate raw JSON keys are rejected, imported extra alias declarations are
shown and retained for explicit correction, and the existing backend
blocks ambiguous/duplicated/colliding identities on preview.

## Controlled synthetic browser benchmark (two facts, three authors)

`CHROMIUM_PATH=/path/to/chromium python scripts/smoke_guided_native_mapping.py`
uses the exact original synthetic foodservice fixture; no config imports,
no customer inputs. It compares manual and guided first mapping using
actual browser file pickers, typing, selections, upload APIs and native
closure export. The manual run uses the advanced alias JSON toggle.

| Counts | Manual | Guided |
|---|---:|---:|
| Contract text entries / clicks | 12 / 1 | 12 / 1 |
| Mapping free-text entries | 14 | 11 |
| Mapping clicks | 5 | 15 |
| Mapping file pickers | 3 | 3 |
| Approval/preview/review/export clicks | 4 | 4 |
| Total logical browser controls | 39 | 46 |
| Triage calls | 0 | 5 |
| Proposed native cell changes / already current | 5 / 1 | 5 / 1 |

Both runs produce exact same contract SHA, preview SHA and all three mapping
SHA references, independently checked native XLSX, CSV and DOCX copies with
unchanged controls and formatting. The original guided prototype took 58 total controls; removing the generic second confirmation and using direct selectors reduced 12 clicks. The remaining greater click count is an explicit
tradeoff, not evidence of faster work: the known fixture's manual path is
shorter; the guided path avoids typing exact header names or raw alias JSON
and helps find source structure before mapping. More structured alias inputs
replace fewer but more complex JSON fields. No time savings or human ROI is
claimed; repeated office schema should use the separate verified mapping
profile instead of redoing first-use guidance.

### Revisión adversarial de declaración y fuentes

La respuesta de triage identifica también el localizador exacto seleccionado
(`selected_locator`); el cliente comprueba igualdad literal del localizador y
los bytes SHA-256, y coordenadas de encabezado o tags observados en el alcance.
Si cambia el archivo (incluso con el mismo nombre) o la referencia de sesión
durante la lectura, no aplica opciones antiguas. Importar la configuración
JSON completa rechaza claves duplicadas incluso con escapes Unicode, antes
de convertir a objetos de mapeo; no se elige el último alias por accidente.
La guía sigue sin aprobar el contrato ni confirmar una revisión de salida.
