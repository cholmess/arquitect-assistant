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

## Evidencia con dos revisiones de fuente publicadas (no sintéticas)

Aalseth Residence, atribución al equipo completo de OpeningDesign,
**CC BY-SA 4.0**, verificada en los README de ambos commits
([A](https://github.com/OpeningDesign/Aalseth_Residence/blob/b39c36248d0c167eaf014ea25ca3af12ad074e17/README.md)
y [B](https://github.com/OpeningDesign/Aalseth_Residence/blob/70e393fddbe19b5e1679150c99327367d3f7b48c/README.md)).
Los cambios publicados [A](https://github.com/OpeningDesign/Aalseth_Residence/commit/b39c36248d0c167eaf014ea25ca3af12ad074e17)
y [B](https://github.com/OpeningDesign/Aalseth_Residence/commit/70e393fddbe19b5e1679150c99327367d3f7b48c)
actualizan el IFC con partes del mismo proyecto; mismo archivo
`Models & CAD/BIM/3196 Aalseth Lane.ifc`. Las exportaciones originales
indican 8 y 9 de noviembre de 2019, respectivamente. Identidad del
proyecto IFC igual, no son archivos de especialidades distintas ni
revisiones sintéticas plantadas. No se acredita emisión contractual,
permiso o verificación profesional.

- A: 16,368,508 B,
  `25132df2c591828ba94156e77abe3cdcce85f226324ea7fa3af2e458b973064b`.
- B: 16,515,675 B,
  `16890fd7fd4e2cbc23afebdd1b387e97d05bf189db574ceb2fb6f5c6c9d0abd3`.
- Inspección independiente de los originales locales: ambos IFC2X3,
  factor SI 0.3048 m/pie, mismo contexto 3D con matriz WCS identidad y
  TrueNorth coincidente, mismo GUID de nivel #145 y matriz compuesta de
  colocación del nivel. Testigo reproducido por el registro: origen SI
  `[0,0,0.0603250000000001]`, vertical, rotación XY
  `-2.380000000000001°` en ambos. Se declara explícitamente mismo marco
  SI sin transformación **sólo para esta investigación**. Estas
  observaciones no comprueban georreferenciación ni alineación profesional.

Para repetir: usa sólo originales locales autorizados de los commits fijados
y comprueba las huellas antes de leer. Se mantuvo la selección anterior
de [la investigación de escala](MIXED_NATIVE_LICENSED_SCALE.md), sin buscar
cambios a posteriori. En el inventario exacto de cada original selecciona
explícitamente el nivel #145 y sus GUID/STEP; muros #31848, #125356,
#132378 (A), #32810, #126448, #133533 (B) y un mueble #16826 (A),
#17786 (B). Comprueba GUID único y clase igual de cada par antes de declarar
la selección. Dos vistas explícitas AR (corte absoluto z=1.260325 m,
banda 0.060325–2.460325 m) y EQ (proyección z=1.260325 m, banda
0.060325–1.260325 m); roles de presentación arquitectura y otra
respectivamente, **sin contexto** en ambas. La única etiqueta de EQ usa
el Tag escalar literal único del mueble seleccionado, observado por el
catálogo, offset XY [0,0.5] m respecto del bbox emitido, altura 0.25 m
declarada por el investigador. No hay simbología ni diseño de equipos.
Papel de práctica sintético combinado generado localmente con
`generate_mixed_native_training.py:make_template()`, A3 1:100, mismos
IDs de hoja R-A01/R-E01, metadatos explícitos de investigación
RESEARCH-A/RESEARCH-B y fechas 2019-11-08/09 (no vigencia verificada).
Usa la preparación de inventario y declaración, revisión exacta de
plantilla y `plan` de [vistas nativas declaradas](DECLARED_IFC_NATIVE_DRAFTS.md)
por separado. Declara dos pares AR→AR y EQ→EQ, y ejecuta el comando
`timeout -k 2s 240s python scripts/mixed_plan_revision.py ...` de arriba
con los doce originales exactos locales y el JSON de pares. No se requiere
ejecutar ninguna lámina. No se publican IFC, JSON derivado ni Tag literal.

**Resultado secuencial real**, código 1a87709; sin repetir ni ampliar
límites, ni seleccionar cambios a posteriori. Máquinas/tiempos observados,
no horas-hombre:

| Medida | A | B |
| --- | ---: | ---: |
| Inventario (s) | 4.316 | 3.296 |
| Catálogo Tag (s) | 3.086 | 2.816 |
| Preparación plan (s) | 37.777 | 39.427 |
| AR seleccionados / emitidos / segmentos | 3 / 3 / 74 | 3 / 3 / 74 |
| EQ seleccionados / emitidos / segmentos | 1 / 1 / 7 | 1 / 1 / 7 |
| AR excluidos | 1,049 | 1,118 |
| EQ excluidos | 1,051 | 1,120 |
| No resueltos por vista (incluidos en exclusión) | 471 | 471 |

Registro CLI: 71.051 s (dentro del plazo 240 s), 25,679 B, huella raw
`1e1f917e89f53fab21e42792db0f72ac8e62af81ee8ff384877f1630aaf89379`.
Dos pares comparables, cero abstenciones de ámbito; cuatro ocurrencias
con endpoints 2D seleccionados iguales, cero cambiadas, omitidas o
seleccionadas de un solo lado. Una etiqueta literal con observación igual.
Ambas hojas declaran distinto campo de fecha y revisión por decisión
explícita de investigación: no son cambios deducidos del modelo.
La evidencia de presentación/viñeta cambia aunque los endpoints seleccionados
coincidan. Se registraron los STEP locales renumerados y aumentaron los
excluidos. Las cuentas de segmentos de todo el trabajador también difieren
(AR 5,889→5,873; EQ 6,640→6,647), pero su geometría **no fue comparada**.
Este caso no valida detección de un cambio seleccionado real ni permite
concluir que la lámina o el modelo no cambió.

La entrada agregada exacta fue 33,585,464 B, bajo el límite CLI de 64 MiB,
pero supera el límite de portal de 32 MiB por 31,032 B incluso antes del
encuadre. **No se intentó el portal**, no se recortaron fuentes ni se
aumentaron límites. Ambos originales quedaron byte por byte intactos;
se eliminaron los temporales privados, sin producir DXF/PDF/ZIP ni publicar
planes, registro derivado ni geometría. No se demuestra aceptación de
oficina, cumplimiento técnico, diseño, ahorro humano o ROI.

### Cohorte independiente predeclarada antes de evaluar su geometría

El primer testigo seleccionado sólo mostró endpoints iguales. Como segunda
prueba de falsación en las mismas dos revisiones públicas autorizadas se fija
otra selección **antes** de observar los endpoints: nivel BASEMENT, STEP139
y GUID `0fnU52hGXBsOesFaOVJqr6` en ambos inventarios. Tomar hasta los
primeros doce GUID en orden lexicográfico ASCII, de la intersección de
ocurrencias con identidad globalmente única, clase exacta idéntica
`IfcWall` o `IfcWallStandardCase` y pertenencia directa comprobada al nivel
en ambos inventarios. Excluir los tres GUID del primer corte. No filtrar por
geometría, representación, omisión, extensión, cambio esperado o resultado
de comparación. Si hay menos de doce, conservar los disponibles; si no hay
ninguno o no se verifica el nivel, abstenerse. No sustituir miembros.

Una vista independiente AR, corte absoluto z=-1.1 m y banda [-2.321,0.061] m
(referencia del anterior ensayo acotado del sótano); mismo marco de proyecto
declarado sin transformación, sin contexto ni etiquetas. Plantilla
sintética combinada ya descrita, A3 1:200 (viewport 76.8×40.8 m en SI),
seleccionada antes de evaluar esta cohorte en función de la escala anterior
del sótano. Metadatos de investigación RESEARCH-A/RESEARCH-B, no emisiones
aprobadas. Un solo intento secuencial de ambos planes y registro exacto
CLI dentro de los límites existentes; si falla no cambiar banda, escala,
papel, selección, marco, fuentes o límites para forzar éxito. Cualquier
abstención o transición de omisión seguirá siendo un resultado legítimo.
No se publicarán originales ni derivados.

Resultado del único intento, código base 7548a80 y protocolo fijado
en ca84e8e antes de evaluar geometría:

| Medida | A | B |
| --- | ---: | ---: |
| Candidatos directos únicos con clase admitida (antes de intersección) | 65 | 63 |
| Inventario (s) | 3.376 | 3.176 |
| Plan (s) | 28.826 | 32.149 |
| Seleccionados / emitidos / segmentos | 12 / 10 / 158 | 12 / 10 / 158 |
| Excluidos | 1,040 | 1,109 |
| Mismo nivel, no seleccionado | 145 | 193 |
| Otro nivel directo | 424 | 445 |
| No resueltos | 471 | 471 |

Intersección exacta de 47 GUID/clase; se conservaron los primeros doce:
once IfcWallStandardCase y un IfcWall. Los dos planes estuvieron sin
bloqueos. Registro CLI exacto en 76.816 s, 23,211 B, huella raw
`1982cdc1c9d7272f3f0c6560804d2881b925fa2e7e36d7111c55d912a60b7eba`.
Un par comparable, cero abstenciones de ámbito. Testigo de ubicación
coincidente (origen SI `[0,0,-2.320924999998722]`, orientación vertical,
rotación XY `-2.380000000000001°`). Diez ocurrencias con los mismos
endpoints 2D observados, dos con omisión en ambas revisiones por
`outside_or_no_section` (una de cada clase; **no** se comparan sus
endpoints ni se sabe si su geometría cambió). Cero endpoints seleccionados
diferentes, selecciones unilaterales o transiciones de omisión.
No se declararon etiquetas ni contexto; cambiaron explícitamente fecha y
revisión de hoja, sin equivalencia de viñeta, bytes o imagen. Las cuentas
del trabajador de todo el original fueron 3,251→3,232 segmentos; no se
compararon esos endpoints excluidos. El aumento de miembros no seleccionados
tampoco acredita creación/eliminación, modificación o conservación de
geometría.

La entrada agregada 33,583,364 B quedó dentro del máximo CLI de 64 MiB,
fuera del portal de 32 MiB por 28,932 B antes de encuadre; no se ejecutó el
portal. Originales locales exactos y atribución CC BY-SA 4.0 en la sección
anterior, hashes verificados intactos al terminar, temporales privados
eliminados. No se generan ni publican dibujos ni datos derivados.

**Límite de la validación pública:** dos cohortes predefinidas, 16
ocurrencias seleccionadas en total (14 comparaciones de endpoints
iguales y dos omisiones sin comparación). Ninguna demuestra una diferencia
real de endpoints seleccionados en estas revisiones. La detección de
cambio seleccionado sigue demostrada por pruebas sintéticas, no por este
holdout real. No se alteró el protocolo ni se eligió una tercera cohorte
para obtener el resultado deseado. No mide aceptación de oficina,
tiempo humano, ahorro o ROI.


For each prior/current side, optionally select exactly six authorized files
together (not a directory or additional files). Review the proposed roles:
one unique ready canonical plan with its exact internal digest; IFC and
template match the plan's name, size and hash; inventory, declaration and
recipe match raw size/hash regardless of JSON filenames or selection order.
A missing, ambiguous, excess or changed file blocks application. The
proposal is not authorship or native replay verification. Explicit Apply
selects only that side's file references; the authoritative assigned list
shows them even when the individual input controls are empty. You can replace
any role manually or discard a pending batch without replacing the existing
assignment. New selections, another busy mode or cancellation invalidate a
proposal/result; pair and frame decisions must be fresh. No files are sent
before the explicit compare, whose original aggregate framing/file limits
and independent server replay still apply. No browser storage, automatic
pairs or attachment. Preserve the exact comparison JSON and both plan
originals in the authorized office folder; if applicable, register the
report as general received evidence for a manually chosen project requirement
and revision, not as a native draft receipt or review.
