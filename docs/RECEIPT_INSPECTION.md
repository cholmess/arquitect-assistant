# Inspección explícita de recibos en el dossier

En un requisito con revisión definida, **Inspeccionar recibo JSON** abre una vista previa separada. Selecciona el JSON exportado por la herramienta (si está en ZIP, extraer el recibo). El navegador calcula SHA-256 de los bytes reales y compara con el resultado del motor aislado. Sólo tras la acción **Adjuntar como recibido** se registra la misma metadata de evidencia del checklist: nombre, tamaño, MIME, revisión y SHA-256. El resultado de inspección es temporal; no se conservan bytes de fuente, contenido del recibo ni nueva estructura de evento. El usuario puede conservar el JSON y repetir la inspección. No cambia automáticamente a revisado/presentado.

Tipos actuales: control externo PDF/DXF; cierre tabular/mixto DXF (recibo JSON separado, no ZIP); expediente de cambio; comparación IFC; borrador IFC para cambio; paquete operacional de reverificación IFC/cierre; revisión documental interna exportada. Cada uno valida esquema/formato, SHA interno y coherencia de estado/conteos/roles/vínculos/grupos según alcance. Para el control, la validación interna reutiliza los vínculos originales embebidos y el inventario declarado, **no** un registro autorizado independiente. JSON no reconocido puede adjuntarse como evidencia genérica sin clasificación.

`POST /api/v1/receipt-inspect/inspect` multipart `file`: JSON hasta 8 MB, transportado por el worker de documentos con límites de memoria, CPU, tiempo y salida. Devuelve sólo tipo, estado declarado, métricas mínimas, hashes, alcance y banderas negativas. No se abre ningún archivo referenciado, no se verifica el estado actual del proyecto ni se autentica al emisor. Un recibo coherente rehashado por terceros no es una firma; inconsistencias internas rehashadas se rechazan.

Pruebas: `cd backend && python -m pytest -q tests/test_receipt_inspector.py tests/test_release_ledger.py tests/test_issue_gate.py`; `cd frontend && CI=true npm test -- --watchAll=false --runInBand src/components/ReceiptAttachmentDialog.test.js src/components/ProjectWorkspace.test.js`. Tras build, `CHROMIUM_PATH=/ruta/chromium python scripts/smoke_receipt_inspector.py` usa recibos reales del piloto sintético retail, servidor local, comprobación exacta de SHA, adjunto recibido sin aprobación, móvil y manipulación rehashada.

## Recibos mixtos y reverificación IFC
El cierre mixto declara `native_dxf_sources` con hash/tamaño/ruta de fuente original en ZIP. Se coteja ese inventario, roles y evidencia literal de ATTRIB (layout, bloque, handles, etiqueta, posición e índice), sin acceso a bytes de la fuente o copia DXF; la inclusión real y diferencia exacta requieren el ZIP y el verificador de cierre. El expediente mixto distingue roles de atributos de los tabulares, incluso cuando no se declaran roles tabulares. No implica que el PDF o plano refleje ese atributo.
El paquete `ifc-closure-reverification/v1` admite el formato operacional original y su extensión explícita `native_dxf_original_reread`. Se verifica su hash, coherencia de fuentes declaradas, filas IFC, hashes y roles de copia, conteos y discrepancias; al declarar fuente DXF original releída se exige formato/rol DXF y prueba de atributo coherente, mientras Office original sigue no releído. **La inspección del recibo no vuelve a leer IFC, ZIP ni DXF**. Los conteos provienen del paquete y no prueban autenticidad ni vigencia del proyecto.

## Procedencia literal y replay de originales
`office-literal-register/v1` reconoce el alcance elegido y su hash, coordenadas seleccionadas y hashes del original/CSV derivados declarados; no adopta el CSV como fuente ni como documento aprobado. `office-literal-reverification/v1` distingue reproducción exacta declarada de bloqueo, coteja orden de verificaciones, referencias y conteos de alcance; si está bloqueado no muestra conteos de alcance verificado. Para comprobar bytes y procedencia, repite la reverificación con los tres archivos originales de esa operación.

`gate-source-reverification/v1` distingue replay estricto con metadatos coincidentes de replay con pendientes. Ambos son recibos de una operación declarada, no una nueva ejecución del control PDF/DXF. Estado, conteos e inventario declarado deben ser coherentes y el informe declarado reproducido debe coincidir por SHA. El replay con pendientes no transforma un control inconcluso en conformidad.

El inspector sólo valida la autorreferencia criptográfica y la estructura/estado declarado de estos tres JSON, no reabre originales ni otorga autenticación, aprobación, autoridad o vigencia. Se adjuntan únicamente como recibido, con la misma metadata de revisión y sin cambio de esquema del dossier. Los recibos literales se restringen además al parser de procedencia (2 MiB, profundidad y estructura acotadas).

## Constancia de replay de paquete archivado
El JSON `release-review-archive-replay/v1` se reconoce con su digest,
inventario exacto declarado de siete miembros, tamaños y conteos coherentes,
estado pendiente o bloqueado y límites negativos. Sólo inspecciona ese JSON;
no recibe ni reproduce el ZIP, no lee originales ni acredita autenticación,
vigencia, aprobación o presentación. Se adjunta exclusivamente como recibido,
sin persistir contenido del recibo o cambiar el estado a revisado.

En una constancia compacta de replay archivado, los bloqueos declarados deben poder explicarse por el número de vínculos no coincidentes, láminas/cambios sin vínculo y a lo sumo un bloqueo de control. Sin el expediente no se puede identificar qué fila se bloqueó. El navegador enlaza también el estado, digest propio, conteos, referencias y alcance mostrados al JSON seleccionado; una respuesta que reutiliza la huella correcta pero convierte un bloqueado en pendiente no permite adjuntar. Una constancia completamente inventada y coherente puede pasar sólo como declaración autocontenida no autenticada, nunca como replay independiente, revisión ni presentación.

### Recibos de borrador nativo IFC

Se admiten los recibos JSON exactos de `drawing-production-work-order-receipt/v1`,
`declared-ifc-native-receipt/v1` y
`declared-ifc-native-literal-tags-receipt/v1` (máximo 128 KiB cada uno).
Usa **Inspeccionar y adjuntar recibo** desde el requisito y revisión elegidos en
el expediente, selecciona exclusivamente el JSON y, después de revisar el
resumen, pulsa **Adjuntar como recibido**. Se conserva sólo metadato de la
evidencia (nombre, revisión, tamaño y SHA-256); guarda el original por separado.
No se modifica el estado del requisito ni se asocia a un proyecto de forma
automática.

El motor aislado verifica el digest canónico, campos exactos, marcadores y
banderas declarados, identidades y límites de bytes, rutas y códigos únicos,
conteos de láminas/artefactos/trazos, coherencia de vistas/contexto y, cuando
corresponda, selección literal de Tags, identidad STEP/GUID/clase posible en
un esquema instalado, fuente/Tag SHA, anclaje declarado y colisión conservadora
entre etiquetas. Sólo se evalúan las declaraciones presentes; un recibo mixto
no contiene todos los roles, planos de corte, límites de viewport ni la escala
del plan, y esa información no se inventa. El resumen del navegador se liga
al JSON exacto seleccionado; ningún resultado de inspección prueba origen o
visibilidad de un archivo real, la actualidad de las fuentes, fidelidad
gráfica, aprobación profesional ni reproducibilidad de un ZIP. La verificación
de originales y/o paquete requiere el flujo correspondiente por separado.

La inspección de estos recibos nativos también descarta contradicciones de
conteos con los límites reales de extracción/paquete: en una lámina ordinaria
la especialidad incluye los trazos de arquitectura más sus propios trazos
positivos; en vistas mixtas se exige una solución entera positiva de los
conteos declarados de vistas primarias y su contexto explícito, dentro de
una búsqueda acotada que se abstiene si no logra una prueba de factibilidad.
Los distintos miembros DXF/PDF no pueden declarar una misma huella de bytes.
Esto no identifica las líneas originales ni demuestra el alcance de una
fuente: no se reabren los originales o el ZIP. Cambiar el requisito o su
revisión invalida la inspección pendiente; adjuntar vuelve a cotejar el
alcance vigente y conserva únicamente metadatos de evidencia recibida.

The workspace browser acceptance creates actual ordinary and labelled mixed
native draft receipts using the isolated worker and passes them through the
multipart inspection endpoint. It verifies the exact response bytes and
receipt digest, then explicitly attaches received-only metadata to a chosen
requirement/revision. Altered summaries, resealed false approval, and stale
revision or project selection in another tab must not attach. The smoke
never uploads native sources or the draft archive, and does not establish
receipt authenticity, approval or scope correspondence.

### Independent fictional coordinator handoff

A separate operator opened the actual built portfolio, created a fictional
project/technical-delivery checklist, added the explicit native-drawing
requirement for the training sheets, and declared revision DEMO-R0. The operator
read the optional workflow guide, independently matched the previous synthetic
native plan and ZIP to the exact receipt, then selected only that JSON in the
inspector. The dialog showed the chosen project, requirement and revision and
the lack of source/ZIP replay or authenticated approval. After explicit receipt
attachment, the portfolio showed one of six requirements received, zero
reviewed and zero presented. Refresh preserved the state and the exported
project JSON was byte-identical. Only receipt metadata and history were
stored, with review and submission null; the four synthetic originals were
unchanged. This is evidence of a bounded handoff in a fictional project, not
proof of real-office usability, human savings, source authenticity or approval.
