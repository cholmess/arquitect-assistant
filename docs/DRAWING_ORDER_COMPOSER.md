# Inventario de fuentes y compositor explícito de orden de planos

Complementa la orden local de primera generación IFC nativa descrita en
`DRAWING_PRODUCTION_WORK_ORDER.md`. Evita que el operador o agente escriba
manualmente hashes/tamaños, replique la asignación de especialidades o copie
valores de viñeta de una lámina de muestra. El CLI no añade rutas, no lee directorios
por búsqueda automática, no ejecuta geometría ni modifica archivos fuente.

El portal local optativo ofrece el mismo inventario y compositor mediante
selección de originales, catálogo observado, formulario sin JSON obligatorio
y editor JSON avanzado explícito de decisiones. Antes de ofrecer una confirmación,
el navegador reconstruye la orden exacta y exige una asignación STEP/GUID observada
y distinta por cada fuente y alias, además de un registro de láminas que cubra
exactamente todas las combinaciones nivel/especialidad. Rechaza también
contradicciones de identidad de nivel/ancestría dentro de una fuente; no supone
equivalencia entre GUID de diferentes IFC. El servidor sigue releyendo originales:
estas comprobaciones no prueban registro geométrico ni autoridad.
Ver [guía del portal](LOCAL_DOCUMENTARY_WORK_ORDER_PORTAL.md); no habilita
ninguna ruta pública ni producción por defecto.

## 1. Inventariar sólo fuentes explícitamente elegidas

```sh
python scripts/drawing_order_composer.py inventory ./sources \
  --ifc arq.ifc --ifc ele.ifc --template office.dxf --output inventory.json
```

El inventario registra exactamente nombre, tamaño, SHA-256; relee metadatos
IFC en trabajador existente con niveles GUID/STEP, nombre observado, origen
explícito, unidad, cadena terminal y elegibilidad de *identidad*. Una identidad
seleccionable no es una lámina, una prueba de registro geométrico o una inferencia
de cobertura. No se selecciona ningún nivel ni especialidad por nombre,
elevación, proximidad o una sola coincidencia. La viñeta DXF se inventaría
con layout/INSERT, definición, tags y handles reales. Los valores de campos
no se deducen del texto antiguo. Si la papelería es plana, la oficina puede
crear otro inventario seleccionando **layout y capa** observados explícitamente:

```sh
python scripts/drawing_order_composer.py inventory ./sources \
  --ifc arq.ifc --template office.dxf --flat-layout SHEET --flat-layer TITLE \
  --output inventory-flat.json
```

El catálogo plano muestra handles/entidades elegibles, no elige una región.
Inventario bloqueado significa que no se produce orden candidata; revisar
fuente, no sustituir ni adivinar su alcance. El inventario es metadato local
privado, no publicar textos de una viñeta real.

## 2. Declarar sólo las decisiones que corresponden al operador

JSON de decisiones `choices.json`. El ejemplo contiene marcadores para
explicar el contrato, no una selección ejecutable universal. Comenzar con
schema + hash del inventario si faltan decisiones; el compositor devolverá
rutas exactas de campos pendientes, incluyendo archivos, niveles o combinaciones
nivel/especialidad faltantes. Todas las fuentes inventariadas requieren rol
explícito; no se descarta una automáticamente.

```json
{
  "schema":"drawing-production-choices/v1",
  "inventory_sha256":"<exact inventory_sha256>",
  "work_order_id":"CASE-DECLARED",
  "frame_declaration":{"reference":"Explicit common-frame declaration","confirm_common_project_coordinates":true},
  "sources":[{"name":"arq.ifc","discipline":"arquitectura","level_bindings":[{"level":"N1","storey_guid":"<exact GUID>","storey_step_id":42}]}],
  "levels":[{"level":"N1","section_z":1.2,"band_bottom":0,"band_top":3}],
  "scale":100,"paper":"A3","room_tags":false,
  "sheet_profile":{"schema":"office-sheet-profile/v1","project_code":"P01","project_title":"Declared project","office":"Declared office","purpose":"Documentary review","sheets":[{"level":"N1","discipline":"arquitectura","sheet_id":"A01","title":"Existing architecture","revision":"R1","date":"2026-12-29","prepared_by":"Declared operator"}]},
  "template_selection":{
    "name":"office.dxf","sample_sheet_id":"A01",
    "request":{"schema":"office-native-titleblock/v1","layout":"A3","insert_handle":"<observed handle>","static_text_handles":[],"fields":[{"tag":"ID","role":"sheet_id"},{"tag":"REV","role":"revision"},{"tag":"SCALE","role":"scale"}],"confirm_blank_stationery":true,"confirm_paper_mm":true},
    "placement":{"schema":"office-sheet-placement/v1","reserved_rect_mm":[295,2,405,50],"viewport_rect_mm":[15,60,405,250],"confirm_reserved_area":true}
  }
}
```

No hashes, tamaños, `source_sha256` ni valores de muestra duplicados en las
decisiones. El compositor mide las identidades y repite sólo declaraciones
explícitas: copia especialidad por archivo al manifest y toma valores de los
roles vinculados de la **lámina de muestra escogida por ID exacto**; escala
proviene de la declarada. No elige el primer campo, nivel, hoja o bloque.
El perfil de hojas debe cubrir todas las combinaciones explícitas. La viñeta
plana admite la solicitud existente `office-native-titleblock-flat/v1`, con
`geometry_handles`, `static_text_handles`, `fields` (`source_handle`, `tag`,
`role`), y las confirmaciones explícitas neutra, papel, sustitución de fuente
estándar y descarte de XDATA; sin `source_sha256` ni `value`. Sólo handles
observados en el inventario plano elegido son elegibles. No adivinar valores
ni papelería autorizada.

## 3. Previsualizar papel y confirmar sólo la selección exacta

```sh
python scripts/drawing_order_composer.py compose inventory.json choices.json ./sources \
  --output template-review.json
```

Se relee el inventario original por bytes exactos: volver a inventariar si
cambia una fuente, si se altera/rehashea el inventario o si se lo reformatea.
Faltantes devuelven diagnóstico `choices_required`, no orden parcial. En una
selección completa se reproduce la vista previa existente de viñeta, se valida
su configuración y el layout/valores de cada hoja, y se entrega
`template_preview_required` con la vista previa completa. El campo
`required_template_confirmation_sha256` confirma la composición completa:
identidades de bytes crudos de inventario y decisiones, preview original,
layouts/valores de todas las hojas y orden candidata exacta. El hash nativo
de la hoja de muestra se devuelve por separado en
`native_template_preview_confirmation_sha256` y **no** autoriza la composición. Aún no se
extrae geometría ni se autoriza generación. Leer todas las decisiones y hojas, y suministrar
explícitamente el hash de composición (no el hash de la plantilla nativa):

```sh
python scripts/drawing_order_composer.py compose inventory.json choices.json ./sources \
  --confirm-template SHA_COMPOSICION --output order.json
```

Si coincide, la salida es una orden candidata literal
`drawing-production-work-order/v1` válida. La confirmación de plantilla no
es firma, aprobación ni autorización de producir planos. Cualquier cambio en los bytes de decisiones (incluso formato), selección,
valores de hojas distintas de la muestra, colocación o declaración de
coordenadas requiere una confirmación nueva. La orden conserva el hash nativo
original requerido por el compilador, no el hash de consentimiento exterior. La orden candidata
se puede entregar al operador ya existente, siempre en etapas separadas:

```sh
python scripts/drawing_production_work_order.py plan order.json ./sources --output drawing-plan.json
# Sólo después de revisión humana de fuente, geometría, alcance, omisiones,
# advertencias y confirmación del plan exacto, etapas execute y verify existentes.
```

No hay automatización de alineación, clasificación de especialidades, selección
por nombre, equivalencia de nivel, geometría, ingeniería, firma o presentación.
El compositor no llama el plan ni la generación, no hace una aprobación por
haber visto el hash ni escribe un checklist. La orden posterior puede bloquear
por geometría/omisión de láminas; la previsualización de papelería no lo evita.

Local, sin rutas/red, fuentes regulares únicas, no symlinks/hardlinks/FIFOs ni
ascendencia de ruta, tamaño previo a lectura, directorio/archivo rechecado,
salida nueva privada y exclusiva. Límites existentes 1–6 IFC, ≤16MiB cada
uno, ≤60MiB total, plantilla ≤15MiB; inventario/diagnóstico ≤2MiB, decisiones
≤512KiB. Trabajadores y límites originales, parent local 3GiB/90CPU-s. Usar
límite de wall externo acorde a capacidad; no se midió concurrencia.

## Evidence and interaction proxy

Synthetic two-source/one-level fixture: candidate produced by inventory and
explicit choices equals the prior hand-authored valid work order byte for
byte. Source/file identity, roles, sample-field values and template recipe
verified; planner/compiler execution were patched to fail if called by the
composer. Native block and explicitly selected flat layer paths, missing
choices, incompatible role/storey/sample/field, stale and coherently resealed
inventory, source hash changes, wrong template confirmation, blocked source,
CLI sparse oversize and symlink refusal, output 0600/no overwrite all tested.

In this fixture the candidate automatically fills 13 repeated/measurement
slots: six size/hash slots (three files), two duplicated role entries, one
repeated template source hash, three sample field values from exact declared
sheet metadata/scale, and one repeated coordinate confirmation. The inventory
SHA and explicitly selected sample sheet ID are additional choices, and a
separate human template hash confirmation remains necessary. This is an
operation/typing-slot proxy, **not** human-time savings or ROI. The office
still declares the actual source roles, precise level mapping, cuts, scale,
frame, native template handles/fields, placement and every sheet metadata.

Final synthetic suite **13/13** passed. One additional actual metadata-only
inventory: OpeningDesign Aalseth Residence, entire project team, **CC BY-SA
4.0** ([license/attribution](https://github.com/OpeningDesign/Aalseth_Residence/blob/master/README.md),
[pinned source A](https://github.com/OpeningDesign/Aalseth_Residence/tree/b39c36248d0c167eaf014ea25ca3af12ad074e17)).
Exact 16,368,508B source hash unchanged before/after, 304,245 STEP identities,
six observed/eligible explicit storey identities, one synthetic native block
candidate and 10,215B inventory, 5.66s metadata read. No geometry plan or
generation, no storey/role/template chosen, no blockers, status
`explicit_choices_required`. No raw input or inventory published. This is
only a read-only local source inventory proof, not time/ROI evidence.
Aggregate `scripts/benchmark_results/drawing_order_inventory_licensed.json`;
reproduce on exact licensed local source with
`python scripts/benchmark_drawing_order_inventory.py /path/A.ifc`.

### Formulario guiado local (sin editar JSON)

Después del inventario exacto, elige el modo de papelería (bloque, plano o
combinado; los dos últimos requieren catálogo explícito de layout/capas).
El portal muestra un formulario guiado ordinario. Comienza sin elecciones de
proyecto, coordenadas, escala, etiquetas, especialidades, niveles, corte,
campos de lámina o viñeta. Una especialidad distinta por IFC, incluida
arquitectura. Agrega cada nivel lógico y declara sus coordenadas/banda;
elige para *cada* fuente el STEP/GUID observado, no el nombre. Los datos de
lámina se completan separadamente para todas las combinaciones de nivel y
especialidad declaradas. La cuadrícula es solamente una lista de ámbitos
declarados; no infiere un diseño.

Elige la lámina de muestra, el INSERT observado o las entidades directas,
los roles de los campos, selecciones/exclusiones explícitas, regiones y
confirmaciones de papelería. El formulario construye las mismas decisiones
`drawing-production-choices/v1` que el editor previo. El botón opcional
«Revisar decisiones del formulario como JSON» o la casilla de modo avanzado
permite revisar/importar decisiones; no es una confirmación. Cambiar una
decisión, modo, original, región o editor invalida la revisión y candidata.
Sólo después de revisar la composición exacta se puede seleccionar la
orden candidata para el **plan separado** y su segunda confirmación
explícita; no se genera ningún dibujo automáticamente.

`scripts/smoke_local_guided_ordinary.py` recorre Chromium móvil con dos IFC
sintéticos originales: arquitectura y una especialidad, las tres variantes
de papelería, composición exacta cotejada contra el servidor y edición que
revoca el consentimiento. La variante de bloque ejecuta además el plan y
obtiene dos pares DXF/PDF con recibo independiente. Es prueba funcional de
flujo sin JSON manual, no tiempo humano, ahorro ni demostración comercial.

### Perfil reutilizable de papelería exacta (sin confirmar)

Tras inventariar los originales y elegir el modo/layout/capas actuales, abre
«Perfil reutilizable de papelería exacta». El formulario guiado permite
descargar un archivo `office-native-stationery-profile/v1` con la selección
explícita de INSERT/handles, mapeos de roles (sin valores de campos), y
rectángulos/declaraciones numéricas de ubicación de papelería. No guarda
archivo IFC, nombre de plantilla, proyecto, orden, escala, lámina de muestra,
revisiones, geometría, etiquetas, permisos ni confirmaciones. No utiliza
almacenamiento del navegador.

El perfil queda restringido al **tamaño y SHA-256 exactos** del DXF original,
modo y catálogo exacto de plantilla, layout y capas observadas. Un archivo
renombrado con idénticos bytes y catálogo puede coincidir; un archivo distinto
con el mismo nombre no. Al importar se vuelve a comprobar el archivo original
seleccionado, el catálogo actualmente verificado, las estructuras y los
handles/roles. Los números se exportan y vuelven a leer en una forma canónica
compatible con el analizador estricto (también coordenadas pequeñas como
`1e-05`); una representación numérica distinta no puede aprovechar la huella
de un perfil ya exportado. La huella interna del perfil sólo prueba consistencia de las
decisiones declaradas, no su origen, autorización, seguridad ni aprobación.

Primero revisa el perfil y la coincidencia visible de las huellas. **Aplicar
decisiones del perfil sin confirmar** es una acción separada: conserva las
decisiones de papelería únicamente, deja intactos los valores de proyecto y
fuentes actuales y exige elegir de nuevo lámina de muestra y confirmar
coordenadas comunes, papelería autorizada, unidades, regiones, sustitución
de fuentes/descartes si proceden. Se comprueba que el formulario releyó
exactamente las mismas decisiones; si un control no admite un valor sin
cambios, se muestra un error y la selección permanece sin confirmar. Cambiar
la selección, los roles, el modo o pasar al editor avanzado durante la lectura
revoca esa importación pendiente. La candidata anterior se invalida; no se
ejecuta ni prepara un plan automáticamente. Los controles del servidor de
viñeta, layout y compatibilidad siguen siendo obligatorios antes de confirmar
la composición y, después, el plan de dibujo independiente.

`scripts/smoke_local_native_stationery_profile.py` usa dos proyectos
sintéticos distintos y una plantilla original de entrenamiento con seis
campos, cinco decisiones directas de papel y 34 entradas numéricas. Reutiliza
sólo esas decisiones en la segunda composición, con archivos IFC nuevos y
DXF renombrado byte a byte idéntico. Es un indicador de controles reutilizados,
no una medición de tiempo humano, ahorro ni éxito en una oficina real.


### Guided operator review

The local ordinary composer shows the raw observed IFC unit and reported
conversion factor alongside each exact source (for example, MILLI METRE:
one source unit = 0.001 m). Cut planes, bands and level coordinates are
declared in metres; paper regions are declared in millimetres. This does
not establish common alignment or change source units or bytes. Missing
unit evidence stays unverified; the full source inventory remains available.

Project, source roles, each explicit level and stationery subgroups may be
collapsed after editing. Summaries show filled IDs/counts and missing
decisions, never an inferred approval or validity. A local missing/invalid
field opens its group and receives keyboard focus. After the exact composition
response is independently bound to the current inputs, a review summary
shows each selected role/source, STEP/GUID level, cut/band, sheet code/revision
and template identity/regions. Open or download the exact JSON for all decisions before
confirming the composition. Any change revokes that summary and consent.
Geometry, omissions, alignment, print and professional review are still pending.
