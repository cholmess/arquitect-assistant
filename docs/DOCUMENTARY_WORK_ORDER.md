# Operador local de orden documental (prototipo)

Este flujo coordina herramientas **existentes** en una orden estructurada, no
es un arquitecto que invente diseño, decisiones o permisos. Un operador
declara el cambio documental ya autorizado por el responsable (la identidad
no se autentica), cada archivo/rol, ID/alias/campo/unidad, los pares PDF/DXF
por lámina y los vínculos de impacto. El agente no genera estos mapeos, no
interpreta decisiones técnicas ni infiere que el alcance esté completo.

## Dos etapas, una salida para revisión humana

* **Plan:** releer las fuentes exactas, obtener el preview de cambios
  literales y el control estricto de código/revisión de PDF/DXF; comprobar los
  vínculos explícitos contra el registro. Los hallazgos se separan en
  cierre literal, metadatos, vínculos, obligaciones nativas manuales y
  revisión humana de contenido. Un bloqueante no borra hallazgos parciales
  de solo lectura. No se crea ninguna copia modificada.
* **Ejecución:** sólo si el plan completo es
  `ready_for_exact_derivative_confirmation`, después de leer todos los
  pasos, valores propuestos, advertencias y fuentes, el operador aporta
  el hash de confirmación exacto y el archivo de plan exacto. Se releen
  los originales, se reproduce el plan byte por byte, se ejecuta el escritor
  ya verificado de copias, se construye el expediente y el paquete de revisión
  existente y se reproduce independientemente el ZIP con su trabajador.
  Cualquier error impide publicar el paquete final. La salida está siempre
  **pendiente de revisión humana de contenido**, no es una emisión ni
  aprobación. La coincidencia de código y revisión no revisa una lámina.

El runner no cambia requisitos de proyecto, no sustituye fuentes, no
elimina roles, no contacta a nadie, no usa modelos o servicios de red. No
añade una ruta HTTP. Utiliza los trabajadores de cierre, control, ledger,
paquete y replay existentes en serie (los límites de cada trabajador
siguen vigentes: hasta 120s de espera, 90s CPU y 3 GiB de espacio virtual
donde aplican los trabajadores actuales). No es un sandbox para código
arbitrario; no se aceptan scripts, comandos o URL en la orden. Una sola
operación local a la vez; no se midió carga máxima.

## Contrato de entrada

Guardar en un directorio privado confiable las fuentes regulares y, aparte,
`orden.json`. Usar nombres simples ASCII (sin rutas, sin enlaces simbólicos
en el directorio de entrada ni en los archivos; sin FIFOs). Cada identidad
incluye nombre, tamaño y SHA-256 de bytes crudos. No se aceptan fuentes
duplicadas por nombre, hash o inodo. El registro de emisión debe fijar los
hashes de ambos archivos PDF/DXF de **cada** lámina. El CSV de vínculos debe
nombrar exactamente los archivos (y página/layout); no se admite un dibujo
declarado que quede sin vínculo.

Estructura exacta (los marcadores aquí no son una orden ejecutable):

```json
{
  "schema": "documentary-work-order/v1",
  "work_order_id": "CASO-DECLARADO",
  "contract": { "approved": true, "approved_by": "<responsable declarado>", "approval_ref": "<referencia>", "changes": [] },
  "mappings": {},
  "gate_config": {
    "pdf_code_box": [0.62, 0.79, 0.99, 0.90],
    "pdf_revision_box": [0.62, 0.90, 0.99, 0.99],
    "pdf_code_prefix": "CODIGO",
    "pdf_revision_prefix": "REV",
    "dxf_block": "MARCO_ENTREGA",
    "dxf_code_tag": "CODIGO",
    "dxf_revision_tag": "REVISION"
  },
  "sources": {
    "closure": [],
    "sheets": [],
    "register": { "name": "registro.csv", "bytes": 0, "sha256": "<SHA-256>" },
    "bindings": { "name": "pares.csv", "bytes": 0, "sha256": "<SHA-256>" },
    "change_sheet_mapping": { "name": "vinculos.csv", "bytes": 0, "sha256": "<SHA-256>" }
  },
  "manual_obligations": []
}
```

Completar `contract` y `mappings` con la estructura existente de Cierre de
cambios, incluidos **todos** los roles requeridos y ningún campo/alias ajeno
al rol. En `sources.closure` declarar un registro de identidad por artefacto
exacto del mapeo. En `sources.sheets` declarar cada PDF/DXF. Los tres CSV deben
usar los encabezados existentes de Control de entrega y Expediente:
`sheet_id,discipline,sheet_revision,pdf_sha256,dxf_sha256`,
`sheet_id,pdf_file,pdf_page,dxf_file,dxf_layout` y
`canonical_id,field,sheet_id,sheet_revision`. Completar explícitamente los
vínculos; una fila pendiente, faltante, inválida o revisión distinta bloquea
el plan. Los cuadros ilustrativos no son un perfil universal.

Si el responsable declaró una alternativa operacional independiente pero una
fuente nativa sigue pendiente, incluir esa obligación explícita:

```json
{
  "role": "schedule",
  "source": { "name": "cuadro-original.xlsx", "bytes": 0, "sha256": "<SHA-256>" },
  "declaration_reference": "<referencia de la decisión explícita>",
  "reason": "Reemisión nativa pendiente; registro operacional no sustituye esa obligación."
}
```

Es un elemento de `manual_obligations`, no una decisión deducida. Su fuente
original se verifica por bytes (no se analiza ni modifica en ese paso).
Cualquier obligación manual declarada bloquea la creación del paquete
combinado aunque el registro operacional resulte literal y los metadatos
coincidan. No eliminarla sin una decisión explícita externa.

La orden admite hasta 512 KiB de JSON (sin claves duplicadas, no finitos ni
anidamiento excesivo), el plan hasta 16 MiB; las fuentes se limitan antes de
leerlas: cierre hasta 1 MiB por archivo con el límite existente, hasta 12
dibujos de 15 MiB cada uno y 50 MiB en conjunto, tres CSV de 256 KiB cada uno,
hasta cuatro obligaciones nativas de 15 MiB (sólo lectura de bytes, no
parser), hasta 64 MiB agregados. Se mantienen los límites existentes de
cambios (100), láminas (100) y vínculos (1000). El plan de mapeo exacto y los
campos de viñeta siguen las restricciones del adaptador.

## Comandos Linux locales

```sh
python scripts/documentary_work_order.py plan orden.json ./fuentes --output plan.json
# Leer plan.json íntegro. Copiar el hash sólo tras revisar cada acción.
python scripts/documentary_work_order.py execute orden.json ./fuentes --plan plan.json --confirm SHA_PLAN --output paquete-revision-documental.zip
```

El primer comando puede publicar un **plan bloqueado** para revisión de
hallazgos; nunca autoriza copias. El segundo no crea ZIP parcial si está
bloqueado, cambió un byte, se rehasheó un plan alterado, falta confirmación o
un trabajador posterior falla. La única salida del segundo comando es el
ZIP de revisión ya soportado por el inspector/replay del producto. Imprime
además un recibo compacto con hashes de orden, plan, paquete, expediente y
replay; no es firma o autorización. Conservar separadamente orden, plan y
fuentes exactas. La escritura es nueva, privada y exclusiva (0600) en un
directorio local de confianza; no se sobrescriben archivos. Los fallos
manejados limpian staging; una terminación abrupta del proceso/anfitrión
puede dejar un temporal privado, revisar ese directorio. El ZIP anidado
mantiene los límites existentes (puede llevar el DXF original de atributos
si fue parte del cierre; no agrega los PDF/DXF originales del control).

## Evidencia reproducible

`PYTHONPATH=backend python -m pytest -q backend/tests/test_documentary_work_order.py`
usa el juego ficticio LUMEN publicado, sin datos privados. Siempre ejecuta
los casos negativos con una fórmula generada en la celda objetivo y un registro
operacional ficticio sin sustituir la obligación nativa, incluido el rechazo
del CLI sin ZIP. Si se define `ORION_SYNTHETIC_DIR=/ruta/autorizada/operator`,
ejecuta además los mismos casos con los originales ficticios locales ORIÓN;
no se copian ni publican en el repositorio. Una ruta explícita inválida falla.

En LUMEN, el plan obtuvo 3 propuestas literales, 2 pares de metadatos
coincidentes y 2 vínculos declarados; el paquete reproduce exactamente el
expediente con revisión humana pendiente, sin revisar contenido. En ORIÓN
el libro con fórmula permanece bloqueado, incluso con metadatos coincidentes;
una alternativa operacional autorizada declarada separadamente obtiene
preview literal pero la obligación nativa pendiente bloquea el paquete
combinado. Las pruebas rechazan plan rehasheado, fuentes cambiadas, vínculos
duplicados/pendientes, falta de autorización declarada, rutas y entradas
simbólicas/FIFO, salida existente; comprueban originales sin cambios y salida
privada. No se midió ahorro, decisión técnica, autenticidad ni capacidad de
producción.

### Límite de entrega entre trabajadores y confirmación exacta

Además de reproducir el plan, el coordinador comprueba el recibo de control
JSON del cierre efectivamente devuelto: directorio ZIP ordinario acotado,
miembro literal único, tamaño/CRC y hash de recibo, contrato, mapeos,
preview y lista de propuestas confirmados. Esta lectura de control no abre
formatos nativos ni sustituye el trabajador de ledger/relectura. Un ZIP
internamente válido de otra orden, fuente, mapeo, alias o valor no puede
producir un paquete con la confirmación de éste sólo porque su propio
ledger y replay sean válidos. El ledger posterior debe coincidir con
los hashes exactos de cierre/recibo, control, registro y vínculos, los
cambios/roles y conteos declarados; el replay verifica los cinco miembros
exactos de la orden y conserva el límite de revisión pendiente. El runner
confía en el código de sus trabajadores aislados; estos chequeos previenen
entregas cruzadas y evidencias contradictorias, no autentican un proceso
hostil ni sustituyen la revisión independiente profesional del contenido.

Para el control de metadatos local, la respuesta se captura por pipe
acotado antes de interpretar JSON, con límite de recibo de 8 MiB y plazo
120 s de pared por trabajador (el transporte ordinario del API no cambia).
El coordinador no inicia trabajador si la orden supera pins o límites;
si el trabajo compuesto supera los límites de cualquiera de los pasos,
no se publica el ZIP final. No hay plazo global más allá de los límites
seriales documentados; un fallo puede consumir el plazo del trabajador.

QA independiente de LUMEN y ORIÓN incluye sustitución de un ZIP de cierre
verdaderamente válido pero con valor, alias o bytes de fuente diferentes;
revisión/miembros de replay falsamente declarados y rehasheados; límites de
salida y plazo del proceso, liberación de permiso tras fallo, publicación
atómica exclusiva y limpieza de staging en fallos manejados. No se
publican fuentes adicionales ni se infiere autorización de la coincidencia
literal de metadatos.

### Interfaz local opcional

Si prefieres una pantalla de operador en vez del CLI de plan/ejecución,
consulta [`LOCAL_DOCUMENTARY_WORK_ORDER_PORTAL.md`](LOCAL_DOCUMENTARY_WORK_ORDER_PORTAL.md).
Es un lanzamiento explícito separado en loopback, no una ruta del servidor
normal; conserva la orden JSON exacta, confirma el plan por separado y limita
las fuentes agregadas a 32 MiB. No crea ni infiere mapeos.

## Preparar una orden sin calcular hashes manualmente

El compositor local opcional **no es una nueva herramienta de aprobación**.
Reutiliza el JSON exacto del contrato/mapeos de cierre con dos claves
`contract,mappings` (como `closure-config.json` de ejemplo), el JSON de los
siete campos de configuración de viñeta (`gate-config.json`), y los tres
CSV manualmente declarados. No acepta como contrato un perfil estructural,
un recibo anterior, un preview ni su hash. Un perfil de viñeta exportado
debe proporcionar sus siete campos de configuración como JSON separado;
el compositor nunca hereda su resultado de verificación.

Crear además `seleccion.json` con este inventario de nombres explícitos:

```json
{
  "schema": "documentary-work-order-selection/v1",
  "work_order_id": "CASO-EMISION-ACTUAL",
  "purpose": "current",
  "current_authorization": {
    "confirmed": true,
    "approved_by": "<responsable declarado en el contrato actual>",
    "approval_ref": "<referencia actual exactamente coincidente>"
  },
  "sources": {
    "closure": ["cuadro.xlsx", "presupuesto.csv", "especificacion.docx"],
    "sheets": ["laminas.pdf", "laminas.dxf"],
    "register": "registro.csv",
    "bindings": "pares.csv",
    "change_sheet_mapping": "vinculos.csv"
  },
  "manual_obligations": []
}
```

El operador debe verificar externamente que el contrato corresponde al
cambio y revisión **actuales** y declarar esa autorización expresa; no
basta que un contrato viejo diga `approved=true`. Los nombres y roles
deben corresponder exactamente al mapeo existente. No se infiere una
asociación por nombre ni se localizan archivos recursivamente. Para un
ejemplo ficticio usar `purpose: "synthetic"` y prefijo de ID `DEMO-`
(permanece en la orden); se rechaza un ID/ref o responsable DEMO reconocible en
modo `current`. Estas son declaraciones, no un detector de datos ficticios,
ni evidencia de identidad/autenticidad/vigencia externa. No se puede
deducir que una autorización anterior siga vigente; confirmar cada
nueva composición es responsabilidad del operador.

Una obligación manual se declara con las mismas claves anteriores
excepto que `source` es sólo el nombre exacto del archivo nativo pendiente,
por ejemplo `"source":"cuadro-original.xlsx"`. El compositor añade
su tamaño y SHA, conserva el motivo/referencia y **no** la sustituye.
Si una obligación sigue pendiente, el runner bloquea la salida combinada.

```sh
python scripts/documentary_work_order_composer.py preview ./fuentes \
  --closure-config closure-config.json --gate-config gate-config.json \
  --selection seleccion.json
# Revisar en terminal local confiable toda la orden candidata, cada fuente,
# rol/campo/alias, control y declaración. La salida contiene esos datos;
# no usar logs públicos. Sólo después copiar el confirmation_sha256 mostrado.
python scripts/documentary_work_order_composer.py compose ./fuentes \
  --closure-config closure-config.json --gate-config gate-config.json \
  --selection seleccion.json --confirm SHA_COMPOSICION --output orden.json
# Todavía no hay preview de cambios, revisión ni copias. Usar el runner:
python scripts/documentary_work_order.py plan orden.json ./fuentes --output plan.json
```

El primer comando sólo lee y presenta la orden candidata, con identidad de
bytes crudos de ambos JSON de configuración, selección y todas las fuentes.
Comprueba tamaño de cada archivo y agregado antes de leer, esquema/mapeos
exactos, ausencia de duplicados por nombre/inodo/contenido y correspondencia
del registro (hashes de dibujos, revisión) y vínculos CSV declarados. No
abre formatos nativos, no llama a trabajadores, no verifica código/revisión
dentro de PDF/DXF, no comprueba la ejecutabilidad de cambios literales ni
infiere alcance faltante. La segunda invocación vuelve a leer y reproduce
la misma composición, exige el hash de confirmación completo, falla si
algún byte o declaración cambió y emite únicamente la orden canónica
privada/exclusiva (0600), compatible con runner y portal documental.
En el compositor las rutas de entrada y el directorio de salida no admiten
componentes ascendentes ni symlinks; las fuentes y declaraciones no admiten
hardlinks (incluidos enlaces a archivos no seleccionados). El directorio de
salida se mantiene abierto desde el inicio; la publicación exclusiva impide
sobrescribir, incluso si aparece un archivo durante la composición. Usar
carpetas locales confiables, no adversarios locales manipulando su sistema de
archivos.
Después sigue siendo obligatorio un **nuevo plan** y confirmación del
runner, con sus mismos trabajadores, límites y bloqueantes.

Validación local:
`PYTHONPATH=backend python -m pytest -q backend/tests/test_documentary_work_order_composer.py`.
Incluye LUMEN ficticio desde partes declaradas, composición real, plan y
ejecución independiente del runner; originales intactos y paquete siempre
pendiente de revisión humana. Pruebas negativas sobre cambios de bytes,
declaraciones obsoletas, JSON duplicado, rol faltante/extráneo, rutas,
symlink/FIFO/hardlink, tamaños, registro/vínculo incompatibles y obligaciones
manuales conservadas. Nada se publica o persiste en un servidor.
