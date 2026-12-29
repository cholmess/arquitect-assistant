# Relectura PDF nativa de campos de cambio aprobados

La coherencia de la viñeta (código y revisión) **no** acredita que una llamada/modelo/equipo se haya actualizado en el plano. Este verificador separado cruza un ZIP de cierre aprobado y comprobado con cajas de campos PDF nativos declaradas por el usuario. No modifica PDF ni CAD, no busca una coincidencia conveniente en otras partes de la página, no hace OCR ni interpreta geometría.

## API

`POST /api/v1/issue-gate/change-fields/verify` multipart:
- `closure`: ZIP exacto de cierre (tabular o mixto DXF); se releen copias y, si corresponde, fuente/copia DXF nativa con la lógica de Expediente de cambio.
- `files`: PDF(s) exactos de reimpresión que contienen los campos.
- `bindings`: JSON, ejemplo:

```json
{
  "schema": "pdf-change-fields/v1",
  "closure_receipt_sha256": "<hash exacto del recibo comprobado>",
  "bindings": [
    {
      "canonical_id": "FX-LAV-01",
      "field": "modelo",
      "pdf_file": "local-017-planos.pdf",
      "pdf_sha256": "<hash SHA-256 exacto del PDF reimpreso>",
      "page": 1,
      "box": [0.075, 0.5166666667, 0.475, 0.6066666667],
      "prefix": "FX-LAV-01",
      "unit_suffix": ""
    }
  ]
}
```

Las cajas se refieren al área de página *mostrada* después de crop/rotación, x0,y0,x1,y1 normalizados desde la esquina superior izquierda. Página numerada desde 1. El cambio debe existir exactamente en el contrato aprobado; los valores antiguo/nuevo y unidad salen de ese contrato, nunca de una declaración editable en el mapeo. Los prefijos y sufijos son literales opcionales. Si el sufijo se declara, coincide exactamente con la unidad contractual. Unidad `texto` no significa que deba aparecer la palabra texto. La comparación de una línea usa tokens nativos exactos con separador de palabras normalizado a un espacio ASCII; no normaliza mayúsculas, valores numéricos, unidades o códigos. Se rechazan valores contractuales no expresables como una línea inequívoca. No se permite reutilizar/solapar cajas de la misma página, duplicar un PDF con nombres distintos ni cambiar el hash declarado.

Una fila `new_value_observed` acredita el texto esperado completo en su caja, con las verificaciones de visibilidad descritas abajo. `old_value_observed` indica que sigue el anterior; `conflicting_value` que no coincide exactamente con ninguno. `source_hash_mismatch`, `missing_pdf_file`, `missing_page`, `missing_evidence`, `partial_evidence`, `ambiguous`, `ambiguous_native_glyphs`, `visibility_unverified` y errores de parseo requieren revisión. Las filas no vinculadas a cambios del contrato se rechazan; los cambios sin caja explícita se enumeran como `unmapped_changes` y requieren revisión. Las restantes páginas se identifican como no examinadas. Sólo si todas las cajas declaradas son actuales y todos los cambios tienen vínculo, el estado es `declared_pdf_fields_current`, **no** «plano completo aprobado».

El resultado vincula SHA de ZIP de cierre, recibo, contrato, solicitud, archivos PDF, cajas/valores, página/crop/rotación y evidencias; `proof_sha256` es integridad, no firma digital. No prueba fecha/autor de reimpresión ni autenticidad externa del recibo.

## Visibilidad y límites

Comparación conservadora de texto nativo: se comparte la lógica del gate de viñeta (extracción de palabras completas, derotación, única línea, trazas nativas no ocultas/opacas, pintura posterior, anotaciones y widgets). Se comprueba multiplicidad de caracteres nativos por palabra frente a su caja, rechazando duplicados o escritura no horizontal en coordenadas nativas (rotación de página sí soportada). Se rechazan clips vectoriales no verificables (sólo clips rectangulares que contienen el campo), todos los grupos de transparencia, incluso Normal/100% (pueden ser máscaras), contraste incierto frente a rellenos/trazos previos e imágenes/sombreado de fondo intersectantes. Sólo se admiten fuentes PDF Base14 Type1 no incrustadas con WinAnsi estándar y diccionario sin mapas ToUnicode, diferencias ni programas personalizados; fuentes CAD/BIM incrustadas, capas opcionales y anotaciones no vacías (incluidos links con apariencia omitida por el iterador) requieren revisión manual. Se comprueban dimensiones mínimas y ausencia de solapamiento de caracteres, y se aplica una prueba raster negativa acotada (144 dpi, máximo 500.000 píxeles del campo) de contraste no uniforme, que jamás prueba lectura de glifos. Esto reduce falsos pases de texto invisible (incluido texto extraíble pero recortado, o negro sobre negro). Puede producir casos manuales conservadores cuando una operación gráfica no afecta realmente al texto. No simula renderizador completo, fuentes, máscaras u otras condiciones de impresión; no certifica visibilidad física/ploteo, diseño, seguridad, equivalencia PDF/DXF ni contenido técnico fuera del campo. El expediente existente conserva su estado de revisión gráfica humana, sin sustituir recibo de gate/ledger. `professional_approval` y `whole_drawing_content_verified` siempre false.

Límites: hasta 12 PDF, 15 MiB por PDF, 16 MiB ZIP de cierre, **50 MiB de entradas totales incluyendo el ZIP**, 100 cajas y 100 páginas por PDF, configuración 256 KiB. Se conserva admisión previa multipart de issue-gate (56 MiB, incluidos overhead/config), trabajador documental aislado con entrada validada y salida en streaming acotada a 8 MiB, revisión por páginas sin conservar extracción masiva de todas. No se persisten originales.

## Verificación reproducible

`cd backend && python -m pytest -q tests/test_pdf_change_proof.py tests/test_issue_gate.py`

La lámina real sintética del piloto retail contiene GR-100 obsoleto en página 1 y GR-200 actual en página 2 mientras la viñeta puede ser correcta. Una línea de dibujo existente atraviesa ambos rótulos del PDF original; los dos campos quedan en revisión manual, sin conservar falsas observaciones. No se cambian los bytes del piloto ni sus hashes registrados. Las pruebas de anterior/nuevo usan una segunda lámina sintética limpia y el cierre real XLSX/CSV/DOCX; también verifican recibo mixto DXF, reimpresión nativa exacta, hash obsoleto, texto fuera de caja, recorte/rotación, clips invisibles, bajo contraste, duplicados, anotaciones/widgets, y ruta real del trabajador aislado. No son datos de oficina ni validación de producción.

## Panel verificable

Componente React independiente `PdfChangeFieldProof` (ruta sugerida `/verificacion-campos-pdf`). Primero cargar ZIP y pulsar «Releer cierre y obtener cambios autorizados». La API multipart `POST /api/v1/issue-gate/change-fields/inspect` recibe sólo el ZIP, ejecuta de nuevo la comprobación real de Expediente de cambio en trabajador aislado y devuelve hash exacto de recibo y campos del contrato (con indicación si su valor admite una línea PDF). No se confía en JSON de recibos leído por el navegador.

Cargar PDF de reimpresión, seleccionar archivo/página y solicitar la vista renderizada del gate. Seleccionar cambio comprobado, prefix/sufijo si corresponde, marcar dos esquinas de la caja sobre vista de página o introducir coordenadas exactas, y añadir caja. El hash usado proviene de la vista del PDF efectivamente enviado al servidor. Repetir por cada campo/página. Quitar y volver a añadir una caja si cambia. Sustituir el ZIP o PDF elimina vínculos obsoletos y resultados; cambios de página/campo/prefijo/caja invalidan la prueba anterior. Los PDF sin cajas no se envían a la prueba. El usuario puede verificar un alcance parcial, pero cambios sin vínculo se informan como revisión requerida.

«Verificar campos PDF vinculados» presenta cada texto esperado y observado, anteriores/nuevos, ambigüedades/faltantes, hashes y cobertura no revisada. «Descargar evidencia JSON exacta» conserva la respuesta del servidor sin reserializarla, útil para revalidación ulterior. El panel no cambia el recibo del gate/ledger ni produce una autorización profesional.

Smoke real desde build de producción con ruta montada:
`CHROMIUM_PATH=/path/to/chromium python scripts/smoke_pdf_change_fields.py`
(ajustar `PDF_FIELD_ROUTE` si la ruta es distinta). Usa cierre retail real sintético + PDF original con valor anterior en página 1 y nuevo en página 2, mapea cajas explícitas por navegador, verifica que ambos campos del original se bloquean por pintura previa intersectante y descarga los bytes JSON exactos. Luego verifica una segunda lámina sintética limpia anterior/nuevo, y crea sólo para la prueba una reimpresión de ésta con ambos valores nuevos, comprueba que cambiar el archivo elimina vínculos/resultados anteriores y verifica los nuevos SHA y campos. No edita PDF de usuarios ni fuentes reales.
