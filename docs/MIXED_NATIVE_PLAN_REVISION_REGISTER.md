# Registro de cambios entre dos planes nativos mixtos reproducidos

**No es reemisión ni comparación de PDFs/DXF reales.** Dos planes tipados
de primer borrador, cada uno reproducido de forma independiente desde su propio
IFC, inventario, declaración de vistas, plantilla y receta exactos. No se genera,
reutiliza, retira ni ensambla ninguna lámina. Se necesita producir y revisar por
separado el borrador vigente. La confirmación de plan es una huella de
reproducción; no acredita aprobación humana, autoría ni revisión vigente.

1. Conserva seis originales de cada lado, tal como los preparó el
   [operador de vistas nativas](DECLARED_IFC_NATIVE_DRAFTS.md). Ambos planes deben
   estar sin bloqueos y tener reproducción exacta. Una receta, recibo,
   archivo de salida o plano auto-declarado no sustituye el plan.
2. Crea un JSON de pares **uno a uno** explícitos. Los números de lámina,
   nombres de nivel y nombres de archivo no infieren pares. Los IDs de vista
   pueden diferir; los no emparejados se enumeran sin comparación. El
   coordinador declara que se trata del mismo marco de proyecto SI sin
   transformación; esto no mide alineación ni autentica la declaración.

```json
{
  "schema":"mixed-native-plan-pairing/v1",
  "prior_plan":{"bytes":1234,"sha256":"SHA256_EXACTO_DEL_PLAN_ANTERIOR"},
  "current_plan":{"bytes":1260,"sha256":"SHA256_EXACTO_DEL_PLAN_VIGENTE"},
  "confirm_same_project_frame_no_transform":true,
  "view_pairs":[{"prior_view_id":"E","current_view_id":"E2"},{"prior_view_id":"A","current_view_id":"A2"}]
}
```

Reemplaza tamaños y SHA por los valores de los archivos exactos (64 hex
minúsculos; por ejemplo `sha256sum plan.json`, `wc -c < plan.json`).

3. Ejecuta localmente, con dependencias verificadas y permiso de lectura:

```sh
timeout -k 2s 240s python scripts/mixed_plan_revision.py \
  --prior-source anterior/mixed.ifc --prior-inventory anterior/inventory.json \
  --prior-declaration anterior/declaration.json --prior-template anterior/office.dxf \
  --prior-recipe anterior/recipe.json --prior-plan anterior/plan.json \
  --current-source vigente/mixed.ifc --current-inventory vigente/inventory.json \
  --current-declaration vigente/declaration.json --current-template vigente/office.dxf \
  --current-recipe vigente/recipe.json --current-plan vigente/plan.json \
  --pairing pares.json --output registro-cambios.json
```

Se comprueba todo el tamaño antes de leer, máximo 64 MiB agregado incluyendo
JSON; se mantienen 16 MiB por IFC, 15 MiB por plantilla, límites ordinarios de
inventarios/recetas/planes y workers nativos. Se requiere archivo regular exacto
sin enlaces ni cambios durante lectura. Reproducciones secuenciales, sólo
informe privado y atómico nuevo (≤8 MiB); nunca se sobrescribe un original,
salida existente o artefacto. El límite externo de pared en Linux
(`timeout -k 2s 240s`) es una protección adicional al límite CPU/AS del
operador y a cada trabajador aislado, no una garantía de capacidad o
latencia: incluso fuentes válidas pueden agotar el plazo y abstenerse.
Una interrupción forzada durante la publicación puede dejar una entrada
temporal privada `.drawing-order-*` en el directorio de salida; ésta no es
un registro válido ni debe usarse como resultado. El nombre final sólo
se publica sin sobrescritura mediante el procedimiento atómico existente.
Revisa el resultado de la operación; no reutilices una salida incompleta
ni elimines otros archivos del directorio automáticamente.

## Interpretar sin sobreafirmar

- Cada par sólo admite comparar endpoints seleccionados si coinciden marco
  declarado, GUID del nivel (STEP se registra por separado), origen de
  colocación observado del nivel, orientación local compuesta vertical y
  rotación XY del nivel, clase de esquema IFC, semántica de unidad
  explícita, rol declarado, modo, plano y banda SI. La huella completa de unidad
  conserva STEP; la comparación semántica omite sólo referencias STEP
  documentadas, no sus valores. No hay tolerancia, alineación ni transformación.
  El testigo de colocación se relee en un trabajador de metadatos aislado por
  IFC original (SHA, población STEP, esquema, unidad, GUID/STEP únicos y
  cadena local explícita). Se abstiene si no se verifica, no es vertical
  según el adaptador local, cambia el origen o cambia su rotación XY. La
  igualdad de ese testigo acotado no demuestra orientación/georreferenciación
  del proyecto ni alineación entre fuentes. Un cambio de ámbito produce
  abstención, sin filas comparadas.
- Las ocurrencias se emparejan exclusivamente por GUID globalmente único en
  el inventario reproducido y **misma clase IFC**. Las selecciones de un solo
  lado no demuestran inserción/eliminación de un elemento del modelo. La
  observación de inventario opuesto distingue mismo GUID/clase no seleccionado,
  clase distinta, ambigüedad o GUID no observado en la población sin aperturas.
- `same_observed_selected_endpoints` significa sólo misma huella+conteo de
  segmentos emitidos 2D en dos vistas comparables; no significa geometría 3D,
  plano o modelo sin cambios. `changed_observed_selected_endpoints` señala una
  diferencia exacta observada, no su intención ni corrección. Si alguno se
  omite no hay comparación de endpoints; se registra cada transición/motivo
  incluso con ambos omitidos por la misma razón.
- Los Tags literales y su declaración de colocación, anchor, altura, envolvente
  observada, cambios de metadatos de hoja, contexto emparejado, paleta,
  plantilla, escala, extensión/viewport y contenido de viñeta se comparan
  por separado. Cambio de plantilla o fuente no es prueba de cambio visual.
  Los contextos sin par o con ámbito distinto quedan explícitamente pendientes.
- Identidades/conteos excluidos se reportan pero **no se compara su geometría**.
  El informe es un registro de evidencia para revisión humana, no equivalencia
  de DXF/PDF, conformidad, diseño, cantidades, autorización, emisión ni recibo
  profesional.

Las pruebas sintéticas reproducen un movimiento real de una ocurrencia
seleccionada y cambio de Tag, otra revisión con movimiento exclusivamente fuera
de selección, renumeración STEP, transición de omisión, retiro de selección,
GUID conservado con clase distinta y cambio de banda/escala/contexto. No
demuestran compatibilidad general de modelos reales ni rendimiento comercial.


QA sintético independiente: se giró una colocación de nivel 0° → 90° (y se
probó inclinación no vertical) con GUID y origen idénticos y preservando
las posiciones globales de todos los elementos hijos. Los dos planes
reprodujeron huellas de endpoints seleccionados idénticas; el registro
se abstiene ahora por orientación distinta o no verificable. También se
probaron cambio de unidad explícita con conversión de coordenadas, desplazamiento
del origen, un STEP reutilizado con otro GUID, GUID duplicado fuera de
selección, cambio sólo de Tag/contexto, y sustitución local de inode antes de
lectura. Los trabajadores de testigo son sólo metadatos, acotados a 45 s CPU,
3 GiB AS, 50 s de espera y 128 KiB de salida por fuente, con la admisión
existente. No se amplían los límites ni las declaraciones de geometría.

## Operador local: comparación sin código para paquetes pequeños

En el [portal explícito de este equipo](LOCAL_DOCUMENTARY_WORK_ORDER_PORTAL.md),
abre **Comparar revisiones de dos planes mixtos exactos (sólo lectura)**.
Selecciona por separado los seis archivos originales de cada revisión (IFC,
inventario, declaración de vistas, plantilla DXF, receta y plan exacto).
El portal verifica nombres, tamaños y SHA-256; selecciona manualmente un
par para cada vista anterior que corresponda, dejando las demás sin par.
Incluso IDs idénticos no se emparejan automáticamente. Declara explícitamente
el marco común sin transformación y pulsa **Comparar los dos planes exactos**.
La salida es exclusivamente el registro JSON descargable, sin ZIP, DXF,
PDF, reemisión, cambio de requisito, vinculación a proyecto o aprobación.
Guarda los originales/planes y el registro en la ubicación autorizada;
el portal no conserva archivos ni metadatos al salir. No hay ruta pública.

La variante del portal acepta **32 MiB agregados de toda la carga**, incluidos
los doce archivos, declaraciones de pares y encabezado lógico. Cada archivo
conserva su límite ordinario. No usa la capacidad mayor de la CLI. El cuerpo
binario se encuadra sin multipart ni archivos temporales; las huellas de
los bytes se revalidan en el operador aislado. Un resultado de escritura,
fuente/plan/pairing equivocado, conteo/presentación incompatible o respuesta
alterada no se ofrece para descarga. El navegador comprueba el digest
canónico y la correspondencia declarada con los planes propios, no relee
geometría IFC ni autentica autores. Tanto el transporte del coordinador como
el navegador recomputan las unidades semánticas desde el inventario exacto
(ignorando únicamente los STEP locales documentados), y comprueban que las
cadenas de ubicación tengan identificadores válidos y no contradigan otras
observaciones del mismo nivel. Si todos los pares de una revisión cuentan
con ubicación explícita, reconstruyen su huella completa. Las ubicaciones
nulas conservan la abstención; el informe no conserva el estado detallado
del trabajador para ellas, por lo que una mezcla de ubicaciones explícitas
y nulas no acredita reconstrucción de toda la huella. El transporte
reproduce además todas las filas, contextos y presentaciones a partir de
los planes e inventarios exactos ya fijados; no invoca otro kernel ni
establece una prueba independiente del marco, la orientación o la autoría.

La comparación se ejecuta en un coordinador Linux dedicado, no en el proceso
servidor. Límite blando 2 GiB AS (duro 3 GiB, los trabajadores hijos conservan
sus límites propios de hasta 3 GiB), 90 s CPU del coordinador, plazo de pared
240 s más hasta 2 s de cierre, 8 MiB de informe. Reproduce los dos planes de
forma secuencial, con trabajadores de IFC/CAD acotados ya existentes. Sólo
en ese coordinador los hijos conocidos comparten su grupo de procesos y
reciben un guard de muerte del padre; el tiempo/cancelación intenta detener
y esperar al hijo activo antes de terminar el grupo. El resto de rutas
conserva su transporte normal. Se reutiliza la misma admisión de una operación
hasta finalizar el envío (carga 60 s, envío 30 s). Cancelar no permite
ocupación superpuesta mientras el trabajador se termina; utiliza CLI revisada
si los límites o el plazo no permiten completar la comparación. Esto no es
un sandbox del SO ni una garantía de disponibilidad ante una avería del
kernel, y no certifica capacidad para toda carga de 32 MiB.

Validación sintética local: dos planes originales (un objeto seleccionado
movido y Tag literal cambiado) produjeron un informe de 19,542 B en 4.61 s
del coordinador, dos de dos pares comparables. Pruebas del portal verifican
también espera del grupo real tras timeout/cancelación y rechazo de ingreso
concurrente hasta recolección, control de Host/origen/credencial/encuadre,
huella de originales y reportes reseñados incoherentes. En Chromium local
se eligieron los doce archivos y pares explícitos, se descargó exactamente
el informe emitido por ASGI, y se bloquearon sustitución del resultado,
cambio de archivo del mismo nombre, par duplicado, otro modo ocupado y
cancelación; no se ejecutó ni se generó un dibujo. No se midió latencia/RSS
máximos ni se certifica capacidad real de oficina con esta muestra pequeña.


The local comparison panel summarizes only the verified report: one card per
explicit pair with comparable selected endpoints or the exact scope abstention
reasons; counts refer to selected occurrences (not additions/deletions of the
model). Omission/selection, literal Tag evidence, declared context pairing,
metadata/presentation and unpaired views remain distinct. An abstained pair
does not display endpoint or per-occurrence Tag equality counts. The full
unchanged JSON is available for inspection and download. Any input or pair
change, new request or cancellation clears the displayed report, including the
raw JSON. The cards do not establish alignment, sheet-byte/visual or model
equivalence, approve content, generate drafts or authorize reissue.
