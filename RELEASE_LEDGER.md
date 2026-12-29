# Expediente de cambio documental (prototipo)

Ruta `/expediente-cambio`. Encadena dos entregables existentes sin confundir sus alcances:

1. **Cierre tabular:** cargar ZIP exportado en `/cierre-cambios`. Se verifica inventario, hashes de recibo/propuesta/confirmación, hashes/tamaños de las copias y se reejecuta la comprobación de roles, valores y unidades sobre los documentos emitidos (CSV, celdas escalares XLSX y texto escalar de tablas DOCX mediante los adaptadores validados del cierre).
2. **Control de entrega:** cargar JSON de `/control-entrega` y el CSV de registro autorizado actual exacto. Se comprueba el hash interno del reporte, el registro, sus revisiones, la coherencia de vínculos, hashes de documentos, evidencia y estado del paquete. Se requiere el recibo del control actualizado con evidencia de trazas PDF; repetir controles anteriores.
3. **Alcance declarado:** cargar vínculo CSV exacto `canonical_id,field,sheet_id,sheet_revision`. La plantilla se genera desde el cierre real. Repetir una fila para otra lámina del mismo cambio; varios cambios pueden apuntar a una lámina.

Ejemplo:

```csv
canonical_id,field,sheet_id,sheet_revision
P-01,material,A101,B
P-01,material,E102,C
```

El expediente conserva roles y celdas revisados, ficha de cada vínculo de lámina y evidencia de código/revisión, coordenadas exactas de las celdas tabulares (hoja/celda XLSX, tabla/fila/columna DOCX o registro/columna CSV), hashes de los insumos y hash del manifiesto. Una lámina sin vínculo, una revisión distinta, una lámina con metadatos pendientes o un paquete incompleto bloquean el expediente. Aun cuando todos los vínculos coincidan, el estado es **revisión humana de contenido pendiente**, no aprobado. El CSV de checklist deja campos para responsable, decisión y referencia de evidencia. No interpreta decisiones anotadas posteriormente como autenticadas.

## API

- POST `/api/v1/release-ledger/template`: multipart `closure` (ZIP) → plantilla CSV, hash de recibo y cantidad de cambios.
- POST `/api/v1/release-ledger/build`: multipart `closure`, `gate` (JSON), `register`, `mapping` (CSV) → `manifest` (`release-case-ledger/v1`), `manifest_json` (serialización del servidor conservada para descargar sin alterar tipos numéricos) y `checklist_csv`.

Límites: ZIP 16 MB, JSON 8 MB, registro y mapeo 256 KB, 1000 vínculos, inventario ZIP restringido. Ambos endpoints procesan los documentos en el motor aislado con límites de CPU/memoria/tiempo, dos plazas concurrentes compartidas y respuesta acotada a 16 MB; no ejecutan los lectores Office en el proceso web. Los archivos originales no se modifican. Se verifica directorio ZIP acotado antes de abrirlo; se rechazan miembros duplicados, contenido añadido y archivos no esperados. Las coordenadas de celdas/filas nativas se cotejan con la propuesta y la relectura; una instalación sin adaptadores nativos rechaza el recibo con instrucciones para actualizarla o usar un cierre CSV. Las diferencias no semánticas en el texto de limitaciones de recibos CSV antiguos no invalidan la evidencia exacta. Las celdas de texto del checklist potencialmente interpretables como fórmulas se neutralizan para uso en hojas de cálculo; el JSON conserva los valores originales.

## Alcance y límites de confianza

- El ZIP contiene las copias CSV/XLSX/DOCX emitidas, no los originales: se verifica el cierre **actual** de esos valores y la consistencia del recibo previo, no se reconstruye ni se autentica el proceso anterior.
- Los PDF/DXF subyacentes y el CSV de vínculos de ese control no se cargan otra vez. Se comprueba el reporte y su registro contra los valores declarados, no el archivo actual disponible en la oficina. Un hash propio demuestra consistencia, no autoría ni autenticidad. Para reportes descargados anteriormente por un navegador que convirtió 400.0 en 400, se recuperan únicamente los tipos flotantes de los campos PyMuPDF conocidos y se exige el hash original; no se toleran modificaciones de datos.
- El vínculo cambio → lámina declara el alcance: no demuestra que todas las láminas afectadas estén incluidas ni que el plano refleje el cambio. No se evalúan geometría, norma, cálculos, firma ni aprobación contractual.
- `source_bindings` y `cases` de la versión 1 separan las fuentes y la evidencia por cambio; un futuro esquema puede incorporar evidencia de revisión IFC u otras fuentes con su propio alcance explícito.
- No es un sistema de colaboración autenticado ni de firma. La evidencia de revisión humana permanece pendiente; requiere desarrollo independiente y validación profesional.

## Pruebas

`cd backend && python -m pytest -q tests/test_release_ledger.py tests/test_release_closure.py tests/test_issue_gate.py`

`cd frontend && CI=true npm test -- --watchAll=false --runInBand src/components/ReleaseLedger.test.js`

`cd frontend && npm run build`, luego desde raíz `python scripts/smoke_release_ledger.py` (Playwright/Chromium). Para el mismo recorrido con un cierre mixto CSV/XLSX/DOCX, ejecutar `LEDGER_NATIVE=1 python scripts/smoke_release_ledger.py`. Ejemplos enteramente sintéticos; no prueban ahorro de tiempo ni aceptación comercial.

### Optional guided declaration of affected sheets

From the exact closure archive, strict gate receipt and current sheet register, **Elegir láminas del registro actual** reads the existing verified closure template and register parser. It presents every explicit change fact and the available current sheet codes/revisions, with no selected defaults or inferred links. Select one or multiple sheets for each change, or explicitly select pending without a link. Duplicate selections are prevented, pending rows remain missing-link blockers on the backend, and a separate scope review checkbox is required. The generated exact CSV uses the existing mapping input/session path; upload/edit/download of manually authored CSV remains available. Changing sources or the session invalidates the guide and any selected generated mapping; editing a link clears the previous mapping and confirmation. Exact closure, gate and register hashes are re-read before using the selected rows. The guide checks gate policy/current register hash; the final backend ledger still independently validates its receipt integrity, package state and mapping. It never verifies impact completeness, drawing content or professional approval.

Reproducible synthetic Chromium: `CHROMIUM_PATH=/path/to/chromium python scripts/smoke_guided_change_sheet.py` after building the frontend with local backend dependencies. Exercises two original invented equipment changes, multi-sheet mapping, explicitly unlinked blocker, exact completed mapping CSV SHA, and stale replacement register invalidation. A separate cold-start browser comparison used two explicit selections and scope confirmation instead of external linkage CSV authoring/upload: 3 more measured logical UI actions overall, one fewer file picker, two read-only requests, no intermediate downloads. External linkage authoring time was never measured, and no human saving or customer result is claimed.
