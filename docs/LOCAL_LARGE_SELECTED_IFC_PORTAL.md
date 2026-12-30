# Portal local experimental: borrador nativo de ocurrencias seleccionadas

**Separado del portal ordinario y de la aplicación principal.** No habilitado
por defecto, sin ruta en main.py, sin proxy/Nginx/Compose, sin servicio
público ni soporte Docker Desktop. Una sesión de operador en Linux x86_64 de
confianza, sólo un IFC original a la vez. No documentos de terceros sin
autorización. El portal ordinario conserva sus límites y rutas.

## Instalación y capacidad

Tras el [preflight local](LOCAL_OPERATOR_ADMIN_PREFLIGHT.md) y revisión de TI,
se exige capacidad visible >=8 GiB total, >=6 GiB disponible (incluyendo
límites de memoria cgroup visibles), >=2 CPU, y confirmación explícita de
equipo dedicado de confianza. Esta comprobación no califica los límites
ocultos, la presión posterior, el navegador ni la capacidad de trabajos
concretos. No iniciar con otros trabajos pesados. El portal utiliza un
coordinador web limitado a 3 GiB AS, un proceso coordinador por operación
(2 GiB AS soft/3 GiB hard, CPU 90s), workers existentes acotados
(3 GiB AS con sus propios límites CPU y wall), un único cupo para todas las
operaciones incluyendo carga, limpieza y envío. Son límites por proceso,
no aislamiento del SO ni garantía de RAM/swap/capacidad. La prueba sintética
ASGI no demuestra el rendimiento de cargas máximas o de cada equipo.

```sh
python -I -B scripts/large_selected_ifc_portal.py \
  --enable-large-selected-local-portal --confirm-dedicated-trusted-linux --port 8766
```

No usar el puerto del otro portal. El launcher imprime un enlace con token
aleatorio de esa sesión en fragmento. Abrir sólo en navegador/perfil limpio
del mismo equipo; no compartir, copiar en tickets, usar proxy, túnel o
acceso remoto. El portal rechaza cookies ambientales, cabeceras de proxy,
origen/Host/par/servidor no locales, HTTPS inesperado y consultas con query.
No registra acceso; cerrar sesión con Ctrl+C y comprobar el proceso terminado.
La aplicación nunca guarda fuentes ni salidas en almacenamiento de servidor;
archivos que el operador descargue y el estado del sistema/navegador siguen
bajo su custodia (no garantía de borrado de swap, telemetría o cachés).

El launcher no se arrancó aquí en condiciones no calificadas. Las pruebas ASGI
sintéticas usan el mismo guard, transporte y subprocesos reales, no son una
calificación de una estación de trabajo de oficina.

## Contrato binario (sólo para esta interfaz)

POST exacto en el origen local, `Authorization: Bearer <token>`,
`Origin` local exacto, `Content-Type: application/octet-stream`, longitud
exacta, sin compresión ni multipart. `X-Large-Selected-Meta-Length` indica
bytes de metadato canónico UTF-8 (máx. 16 KiB). Seguido por los archivos
crudos **en el orden de la ruta**. No hay nombres de rutas de sistema,
lecturas de archivos del servidor proporcionadas por cliente ni endpoints
de carga/descarga persistentes.

Metadato: `{"schema":"large-selected-local-inputs/v1","parts":{...}}`
con cada parte `{"name":"...","bytes":exact_integer,"sha256":"..."}`.
En execute/verify se añade `confirmation_sha256` del plan exacto
explícitamente revisado. Claves exactas, nombres compatibles con el core,
sin separadores de ruta. Primero se verifica el metadato y límites, luego
cada parte se coteja por tamaño y SHA antes de cualquier worker. Recipe,
inventario, selección y plan se cotejan con los originales; no se conserva
confirmación anterior.

| Operación | Partes crudas, orden | Salida |
|---|---|---|
| /inventory | source | inventario exacto de ocurrencias |
| /template-inventory | template | catálogo exacto de viñeta |
| /template-preview | template,request | revisión exacta de la viñeta |
| /plan | source,inventory,declaration,template,recipe | plan seleccionado exacto, puede bloquear |
| /execute | source,inventory,declaration,template,recipe,plan | uint32 BE longitud de recibo + recibo exacto JSON + ZIP exacto |
| /verify | source,inventory,declaration,template,recipe,plan,archive | recibo exacto tras reproducción e inspección independiente |

Topes: origen IFC 96 MiB, inventario/plan cada uno 2 MiB, declaración/
recipe/request cada uno 512 KiB, DXF plantilla 15 MiB, archivo 48 MiB, total
166 MiB **incluido metadato**, catálogo/vista previa de plantilla 2 MiB,
recibo 128 KiB. Sin spool a archivo. El servidor construye buffers acotados
en memoria, no transmisión sin copias ni garantía de RAM para todo equipo.
Un desajuste o exceso devuelve 4xx, no entra al worker; si el cupo ya está
ocupado, rechaza 429 sin cola. Carga 60s, coordinador completo 240s (más
hasta 2s de limpieza de grupo), envío 30s. Se vigila desconexión durante
trabajo; cancelación envía señal al coordinador, espera la recolección
efectiva del hijo activo y mata el grupo restante sin liberar cupo antes.
No se mata/trunca una operación anterior para aceptar otra.

Las operaciones usan el core tipado
[large selected native](LARGE_SELECTED_IFC_GEOMETRY_PREPARATION.md) y
verificador de artefactos existentes; el coordinador no ejecuta operaciones
arbitrarias del worker. Las dos operaciones de plantilla son fijas y sólo
de lectura. La salida también se enlaza con los originales exactos y el
plan con el registro de ocurrencias seleccionadas/no seleccionadas.
Los mismos límites nativos siguen en vigor. Una operación inválida o
no reproducible no entrega resultados parciales. No reutilizar un resultado
fuera de sus originales.

### Registro documental CSV de selección (opcional)

Después de obtener y verificar el recibo del borrador parcial vigente, el
operador puede **descargar manualmente** `selected-occurrences-documentary-register.csv`.
Incluye sólo ocurrencias explícitamente seleccionadas, en el orden STEP de la
prueba exacta, con SHA del IFC, STEP/GUID/clase, pertenencia declarada, vista,
rol/paleta, lámina, resultado (emitido u omitido), razón de omisión o huella de
extremos y número de trazos emitidos. La cuenta de trazos se coteja con el
recibo; no es cantidad de componentes, metrado, BOM, registro de activos,
medida de ingeniería ni evidencia de nivel completo. El CSV se enlaza a las
huellas de bytes exactos del plan, recibo y ZIP confirmados y declara el
alcance parcial, sin aprobación profesional. Nada se adjunta a un proyecto,
se escribe en el IFC ni se envía a otra ruta automáticamente.

El botón no está habilitado antes de un resultado vigente y se revoca al
cambiar originales, configuración, cancelar o retirar permiso. La descarga
recalcula las huellas locales; no reabre originales ni autentica el recibo por
sí sola. CSV UTF-8 con CRLF, celdas entre comillas; si una identidad es
ambigua para fórmulas de hoja de cálculo o tiene controles, se abstiene sin
modificarla. Al importar en Excel/otra herramienta, elige texto para GUID,
STEP, IDs y SHA, pues una hoja puede inferir tipos de forma incorrecta.
Conserva los JSON/ZIP exactos como prueba primaria; editar el CSV no cambia
el plan ni convierte una declaración en aprobación.

Todos los borradores requieren propósito visible
`PARTIAL SELECTED OCCURRENCES`, revisión independiente posterior a ejecución
y el aviso de borrador existente. El recibo acredita la revisión semántica de
ese paquete con sus originales, no una planta completa ni visibilidad/plot
equivalente, firma, autorización profesional, sistema de ingeniería, cambio
de estado del proyecto o reissue histórico. Sin inferencia de disciplinas,
selección, alineación o emisión. Para otras cargas o necesidad de control
de ruta exacta, conservar la CLI local antes documentada.

## Guided browser mode (block stationery only)

The standalone local portal now has a source-first form, without reusing the
ordinary portal token, sources or limits. Authorize the two named originals,
then explicitly read the IFC occurrence inventory and DXF title-block
catalogue. Choose an eligible storey by GUID and STEP, then individual
occurrence checkboxes (50 visible per page, filter is not selection). After
reviewing a page, the explicit add/remove buttons act only on its displayed
eligible rows, showing how many will change; previously selected rows on
other pages or outside the filter remain unchanged. The 3500-selection cap
is all-or-nothing for adding a page; a stale displayed page is refused. Each
actual mutation revokes the previous preview, plan and confirmation. No
whole-source or whole-storey select-all, and no automatic role assignment. The
explicit role, presentation palette, frame, cut/band, sheet identity and
scale are separate decisions. All controls start blank/unselected. Selecting
a replacement original invalidates prior results and permission; declare
authorization again before reading. No source or result persists in the
browser.

The initial form accepts the observed neutral block title-block variant only.
Map the actual tags, including an editable purpose tag, to the current
literal fields; declare separate paper regions and the exact mandatory
`PARTIAL SELECTED OCCURRENCES` purpose. A read-only template preview must
reproduce the declared fields and source hash before its separate composition
confirmation. The plan must account for every selected, omitted and
nonselected occurrence and reproduce the exact template, view and sheet
before generation is enabled. A blocked plan does not emit an archive.
Combined stationery is not automatically converted to a block: use the
separate typed CLI recipe if its scope is explicitly reviewed.

After explicit exact plan consent, the source coordinator repeats source
preparation and independently verifies emitted native artifacts. The UI
checks canonical plan/receipt/manifests, identities, accounting, ZIP framing
and member hashes. It is not an independent IFC/CAD/PDF parser or a geometry,
visibility, plotting, construction, design or approval claim. Downloads are
separate explicit actions only after a verified result. Keep the unchanged IFC
and DXF template together with downloaded inventory, declaration, recipe,
plan, ZIP and receipt. For another independent native check, follow
`large_selected_ifc_native.py verify` with those exact originals and plan
confirmation.

Actual synthetic form test (trusted local test ASGI, not a production-launch
capacity claim):

```sh
CHROMIUM_PATH=/path/to/chromium python scripts/smoke_large_selected_portal_ui.py
```

The test selects two occurrence IDs from a >16 MiB padded authored source;
one is emitted (eight source-tagged lines), one is omitted by the cut, two
are unselected. It checks the purpose in generated PDF and editable DXF,
independently replays the downloaded native archive, and rejects a rehashed
incomplete ledger and a rehashed receipt claiming approval. It tests a
390 px viewport and replacement permission revocation. All data is
synthetic; no real-project performance, professional or office acceptance
follows from this test.

The ready-plan view also reports a read-only utilization diagnostic. It
converts the exact emitted bounding extent in metres into nominal paper
millimetres at the declared scale, divides each dimension and its rectangular
bounding area by the reviewed viewport, and flags when both dimensions use
less than 25% of that viewport (explicit attention heuristic, not an
acceptance criterion). The optional list enumerates the other supported
scales whose same bounding extent fits the same viewport with the plan's
existing 1 mm dimensional margin. It does **not** choose or apply a scale;
any operator edit invalidates the sample and plan and requires an exact new
review/confirmation. Neither fit nor occupancy measures legibility, drawing
density, label placement, plot correctness or office acceptance.

### Reuse neutral block stationery

After explicitly inventorying the current original template, export its
neutral mappings and two paper regions using the optional profile controls.
The selected portal supports the compatible **block** subset of
`office-native-stationery-profile/v1` used by the ordinary/mixed composers;
the catalogue digest is computed over the exact canonical
`{catalog,flat_selection:null}` after omitting only the file identity, while
the profile separately binds template bytes and SHA. A same-byte renamed
template is admissible after fresh inventory, but changed bytes, catalogue,
mode, duplicate or unknown roles/handles, hidden values or authority fields
are refused. This selected mode additionally requires the literal editable
`purpose` role. Flat/combined profiles are not coerced into block profiles.

The exported profile is unconfirmed. It contains no IFC, project, sheet
metadata, source position, scale, authorization, sample, or plan/receipt.
Authorize and select a single profile JSON (128 KiB maximum), explicitly
inspect its exact match, then explicitly apply only the neutral mappings and
regions. The current original is rehashed on export, inspection and apply.
The form checks that the complete imported numeric and literal decisions
round-trip exactly; cancellation, permission withdrawal, replacement files
or changes invalidate the candidate. Applying a profile clears prior
sample/plan/result and requires current neutral stationery, paper units,
regions and partial purpose declarations plus a new exact template
preview, plan and confirmation. No network request is made by profile
inspection/application, and neither source nor profile is stored.

The synthetic repeat test `scripts/smoke_large_selected_stationery_profile.py`
uses two distinct >16 MiB authored sources and new project/sheet/scale
decisions with the same template bytes. Two actual native archives undergo
independent replay. The 14 manual neutral-mapping/region controls (INSERT,
four ATTDEF mappings, one static label, eight coordinates) are replaced by
four profile controls (permission, file selection, inspect, apply) on the
fresh repeat. This is a **control-count proxy**, not elapsed time or a claim
of real office ROI. It includes wrong-template, rehashed hidden value,
tiny-number roundtrip and stale permission/source cases.
## Revisión opcional de candidatos desde una selección anterior

La ruta adicional **POST /selection-transfer** del mismo portal local y
cupo compartido es sólo de registros. Usa el encuadre y autenticación
existentes, con partes crudas en orden exacto: `prior_inventory`,
`prior_declaration`, `current_inventory`, `request` (nombres simples .json).
Los topes respectivos son 2 MiB, 512 KiB, 2 MiB y 4 KiB, más metadato
16 KiB (tope agregado de ruta 4.5 MiB + 20 KiB). No admite IFC, DXF, ZIP,
rutas de sistema ni confirmación de plan. No cambia otros límites.

El [contrato de transferencia](LARGE_SELECTED_IFC_SELECTION_TRANSFER.md)
define el request exacto de revisión individual, vínculos SHA/tamaño de los
tres registros y selección **explícita** del storey actual. La respuesta
canónica es sólo `large-selected-ifc-selection-transfer-worklist/v2`,
hasta 4 MiB. El coordinador aislado y acotado tiene 30 s de wall para esta
ruta (misma limpieza/cupo hasta envío que las demás operaciones). Los
originales IFC no son leídos ni autenticados: el informe liga exactamente
registros aportados, no verdad de fuente.

Cada fila es un candidato a revisión individual o motivo de abstención.
No crea selección, declaración, geometría, plano o aprobación; no aporta
alineación, igualdad de revisión ni prueba de eliminación. Se requiere
volver a inventariar el IFC actual auténtico y elegir explícitamente cada
ocurrencia y los demás campos del nuevo plano. No heredar confirmaciones
del anterior.

### Review prior occurrence candidates (not automatic selection)

After the current IFC has been independently inventoried and an eligible
current storey explicitly chosen, open the optional prior-selection panel.
Authorize, then select the exact prior inventory and prior declaration JSON
(2 MiB and 512 KiB respectively). No prior IFC is sent or reread. Confirm
candidate-only review and explicitly request it. The narrow record-only
endpoint receives just those two records, the current inventory and an
exact bound request; the browser independently validates their canonical
identities, visible STEP/GUID and authored aggregation/containment
consistency, reconstructs the expected row statuses, counts and digest,
and refuses a contradictory result. The underlying declared IFC schema
hierarchy is checked by the bounded worker.

Every prior occurrence is listed, including class change, missing GUID,
ambiguous GUID, changed membership, different chosen storey and changed
authored storey ancestry. A matching GUID or record is not proof of source
truth, object equivalence, geometry, alignment or deletion. Candidate
checkboxes are initially unchecked and provisional; an explicit separate
add action copies **only** the individually chosen exact current step/identity
into the current manual selection. Existing explicit choices are never
silently replaced. A file, scope, edit or permission change invalidates the
candidate display and provisional choices. No prior role, frame, cut,
stationery, scale, approval or confirmation is transferred. The new exact
plan must replay the original current IFC, using fresh current decisions
and independent review.

The actual synthetic browser regression
`scripts/smoke_large_selected_transfer_ui.py` exercises renumbered STEP
identities, changed class, missing and duplicate GUIDs, changed space
membership and a different explicitly chosen storey. It refuses rehashed
false candidate responses and contradictory resealed ancestry records, and
holds a prior File read across permission withdrawal. It then prepares a
real current-source selected plan only after an explicit current selection
and fresh declarations. It does not execute or assert professional
approval, revision equivalence or elapsed-time savings.

### Guard de lectura del DXF en navegador

El miembro nativo conserva el tope existente de 2.600.000 líneas físicas.
Se comprueban primero delimitadores LF directamente en los bytes (CRLF
cuenta una vez, sin línea vacía adicional al final), antes de decodificar y
crear la tabla de líneas. Una prueba sintética no geométrica de 8 MiB
compuesta sólo de LF demostró la amplificación anterior: unos 194 MiB de
RSS adicional en Node antes del rechazo; el preconteo termina al exceder
el tope sin materializar esa tabla. Es un límite del lector, no garantía de
memoria del navegador ni sustituto de la verificación nativa del backend.
La prueba conserva LF/CRLF y terminación exacta, y el smoke local de IFC
sintético >16 MiB con recibo independiente permanece válido.

Auditoría de mantenimiento: el portal ordinario y éste todavía mantienen
guards de acceso separados, aunque comparten lector enmarcado/admisión y
respuesta. La prueba local observó que el ordinario ignora cookies y bearer
en GET estático, mientras el seleccionado los rechaza; ambos rechazan
cabeceras de proxy y requieren bearer explícito en POST. No se observó
bypass de autorización ni se cambió compatibilidad. Conviene conservar
pruebas recíprocas si se unifican guardas en una futura revisión.

### Bounded worker abstention diagnostics

A failed selected-geometry preparation has **no usable proof, plan or native
result**. The local operator may return HTTP 422 with the failure-only fields
`detail`, `reason_code` and `stage` (`selected_geometry` or
`portal_coordinator`). The CLI reports the same selected failure category in
fixed wording. The browser maps only known category/stage pairs to fixed
operator guidance; raw exception detail, source IDs and worker logs are not
displayed. Other invalid input retains the existing generic refusal.

Direct transport observations: `wall_timeout` (actual deadline or
TimeoutExpired), `response_too_large`, `nonzero_exit`, `signal_exit`,
`cpu_limit_signal` (observed SIGXCPU only), `empty_response`,
`cancelled`, `transport_failed`. A signal such as SIGKILL or an unsuccessful
exit does **not** establish whether memory, CPU, external cancellation, a
native library failure or another cause was responsible. Unclassified
errors remain `unknown`. A malformed or contradictory response is
`invalid_response`, not a source diagnosis.

Selected-worker rejection categories include `worker_rejected` (bounded
validation/parser refusal), `source_inventory_changed` (exact replayed
inventory mismatch), `triangle_limit`, `segment_limit`,
`worker_reply_limit` (observed cap) and `memory_error` only when the worker
actually reports a MemoryError. Geometry memory failures are not ordinary
per-occurrence unsupported geometry omissions. No limit, timeout, source
coverage, resource budget or success schema is expanded. Review the original
and a newly declared smaller scope when indicated; no automatic retry,
fallback, or partial geometry promotion.

Existing source holdout abstentions produced before this taxonomy were only
generic failures. Their precise cause remains unknown; do not retrospectively
attribute them to a specific limit or signal.
