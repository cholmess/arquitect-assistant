# Portal local de orden documental (piloto opcional)

Interfaz de operador **sólo en el mismo equipo Linux** para la orden explícita
existente. No es un nuevo asistente de diseño, API remota, LLM, ni sustituto de
un arquitecto. La orden JSON (contrato declarado, roles, mapeos, fuentes, pares,
vínculos y obligaciones manuales) se prepara según
[`DOCUMENTARY_WORK_ORDER.md`](DOCUMENTARY_WORK_ORDER.md). No se adivinan ni se
completan esos datos desde texto libre.

## Lanzamiento explícito y cierre

Antes del primer uso, TI debe completar el [preflight del entorno local y
traspaso al coordinador](LOCAL_OPERATOR_ADMIN_PREFLIGHT.md). En ese entorno
local confiable con las dependencias exactas del backend instaladas:

```sh
python -I -B scripts/documentary_work_order_portal.py --enable-local-portal --port 8765
```

El comando sin `--enable-local-portal` no abre servicio. El operador arranca
únicamente un proceso de loopback en `127.0.0.1`, en el puerto indicado; no
modifica `main.py`, el proxy, el frontend de producción, el instalador/arranque
por defecto ni las rutas existentes. No publicar, redirigir puertos, hacer
túneles ni montar tras un proxy. Usa un **perfil de navegador limpio** y un
puerto/origen local que no haya alojado apps no confiables (sin service worker
previo). El enlace de acceso se imprime sólo en la terminal del lanzamiento,
con un token aleatorio nuevo de esta sesión. Abrirlo en ese mismo equipo, no
compartirlo, copiarlo a un ticket ni guardarlo en el repositorio. No se registra
la cabecera de credenciales ni se reutiliza el token entre lanzamientos. El
listener se reserva antes de mostrar el enlace, evitando mostrar un token para
un puerto ya ocupado. El fragmento no viaja en HTTP y se retira de la URL
y entrada de historial actuales con `replaceState`; eso **no promete borrar
telemetría, sincronización de historial, portapapeles ni datos del navegador**.
No hay cookies ni almacenamiento de navegador de la app. Recargar/cerrar la
pestaña pierde selección, plan y token en memoria; vuelve a abrir el enlace.

Cierra la terminal con **Ctrl+C** al terminar. Espera que termine cualquier
operación en curso; no se conserva un resultado en el servidor. Una petición
interrumpida puede mantener ocupado el operador hasta finalizar el trabajador
acotado; no se libera el cupo antes. No es un servicio multiusuario, un sandbox
para código hostil ni una garantía contra software malicioso del mismo equipo,
perfiles previamente comprometidos, service workers no confiables o un proceso
local que pueda leer memoria/terminal. No usar en un equipo compartido o con
orígenes/proxies no confiables. El archivo de salida se descarga por decisión
explícita del operador a su ubicación local; el portal no crea carpetas ni
archivos de fuentes en el servidor. No se afirma que el SO/navegador no use
mecanismos propios de swap, caché o telemetría.

## Preparar las dos configuraciones desde el producto

En **Cierre de cambios**, declara el contrato y sus mapeos, selecciona los
originales y ejecuta **Verificar dependencias**. En una revisión sin bloqueos,
usa **Descargar configuración de cierre para agente local** (`closure-config.json`).
En **Control de entrega**, selecciona los PDF/DXF, registro, y vínculos explícitos;
verifica la identidad y revisión. Si todo el control coincide bajo la política
estricta vigente, usa **Descargar configuración de viñeta para agente local**
(`gate-config.json`). No es el perfil reutilizable de viñeta ni el recibo de control.
Estas descargas conservan exactamente los valores enviados al control actual;
comprueban sus huellas de fuente/configuración y dejan de estar disponibles al
cambiar archivos, declaración, viñeta o contexto de sesión. Si el control es
rechazado o queda pendiente, corrige y verifica de nuevo; no hay atajo.

Son archivos de configuración solamente (el primero incluye la declaración
personalizada de autorización anterior, no una firma autenticada). No contienen
los originales, la confirmación de ejecución ni un estado de aprobación. El
operador debe seleccionar por separado los originales, registro de láminas, CSV
vínculos de páginas/layouts y CSV vínculos de cambios con láminas; confirmar de
nuevo responsable, referencia, roles y obligaciones manuales vigentes en el
portal, componer la orden y confirmar su plan exacto por separado. No existe
conexión automática entre la aplicación y el portal ni prueba de la autoridad
profesional o vigencia de originales ausentes. Mantén las configuraciones y
originales en el contexto autorizado correspondiente.

## Uso

1. Selecciona el **JSON de orden** real y, separadamente, todos los archivos
   originales exactos enumerados. La página muestra nombre, tamaño y SHA;
   comprueba el SHA-256 de cada archivo seleccionado. El operador vuelve a
   comprobar la orden, límites, nombres y hashes antes de cualquier herramienta
   nativa. Sin mapeo/roles/obligaciones explícitos no hay inferencia automática.
2. **Preparar plan de sólo lectura** ejecuta el plan del runner existente.
   Muestra cinco pasos y bloqueos: cierre literal, metadatos de lámina, vínculos,
   obligación nativa manual y revisión humana de contenido. Abre el JSON exacto
   para revisar íntegramente valores, celdas, advertencias y fuentes. Descargar
   el plan conserva los bytes exactos. Un plan bloqueado es evidencia de revisión,
   no desbloquea el escritor. Una fuente nativa manual pendiente no se convierte
   en equivalente a un CSV operativo aunque ese cierre sea posible.
3. Sólo un plan listo permite marcar la **declaración humana de revisión exacta**
   y ejecutar la orden. El backend vuelve a releer los originales y reproducir
   byte por byte el plan confirmado, usa los trabajadores existentes y verifica
   el paquete. La página coteja el SHA y tamaño del paquete, orden, plan y recibo
   exactos antes de permitir descargar los archivos. Descarga el ZIP de revisión
   y el recibo JSON exacto. No hay presentación, aprobación, revisión del dibujo
   ni cambio automático de estado de proyecto. La coincidencia de metadatos
   nunca se presenta como verificación de contenido. La casilla se reinicia al
   ejecutar; no autoriza una siguiente ejecución. Reemplazar cualquier archivo,
   aun con el mismo nombre, invalida selección, plan, confirmación y resultado.

## Límites y transporte

El portal limita originales a **32 MiB agregados** (más estricto que CLI),
orden JSON hasta 512 KiB, plan hasta 16 MiB, salida de revisión hasta el límite
existente de 42 MiB más recibo acotado. Sigue aplicando límites por formato,
roles y número de fuentes del runner. Si el caso excede el portal, usa el CLI
local ya documentado con sus propios límites, no reduzcas/alteres originales.

No se usa multipart ni archivos temporales para cargar fuentes: orden binaria,
fuentes concatenadas en el orden exacto derivado y plan (sólo ejecución), con
longitudes declaradas y un plazo absoluto de carga de 60 s. La autenticación se
verifica antes del cuerpo; Host, cliente/servidor loopback, Origin exacto y
bearer, sin forwarded, CORS ni compresión/transferencia sin longitud. Se sirve
HTML/JS/CSS local sin dependencias de red, CSP restrictiva, `no-store`, no
referrer. Una admisión abarca carga, trabajo y respuesta (máximo 30 s para enviar
respuesta), no hay cola ni almacenamiento de resultados. El trabajo no bloquea
el event loop; una cancelación mantiene el permiso hasta que el trabajo termina.
Los trabajadores nativos usan sus límites existentes de CPU/memoria/plazo; el
operador limita espacio virtual a 3 GiB y no añade un plazo acumulado de CPU
entre solicitudes de una sesión. No se ofrece capacidad de producción ni
protección frente a un adversario local que controle el equipo.

## QA reproducible

Fuentes ficticias públicas LUMEN y negativos generados (sin omitir pruebas).
El directorio ORIÓN sintético local autorizado, si se indica, agrega casos exactos:

```sh
PYTHONPATH=backend:backend/tests python -m pytest -q backend/tests/test_local_work_order_portal.py
ORION_SYNTHETIC_DIR=/ruta/autorizada/operator PYTHONPATH=backend:backend/tests python -m pytest -q backend/tests/test_local_work_order_portal.py
python scripts/smoke_local_work_order_portal.py --orion-dir /ruta/autorizada/operator
```

Pruebas reales del runner LUMEN: plan y confirmación separados, rechazo de
plan/fuente obsoletos, descarga ZIP/recibo exactos y replay independiente. ORIÓN:
libro con fórmula bloqueado; alternativa operacional literal declarada tampoco
permite crear paquete si la obligación nativa queda pendiente. Pruebas de
transporte: servicio deshabilitado, token/Host/Origin/proxy/duplicados/longitud,
plazo de carga y admisión única durante cancelación y envío de respuesta. No se
publican originales ORIÓN ni se afirman ahorros de tiempo humano.

El smoke Chromium compara también los bytes del plan descargado con una
segunda ejecución independiente del núcleo `op.plan`, no con una reserialización
de JSON de transporte del navegador. El ZIP descargado se reabre con replay
independiente y se coteja su digest con el recibo. La prueba del lanzador real
verifica arranque/plan con su límite de memoria y cierre SIGINT; no imprime la
credencial de la prueba. Ante puerto ya ocupado no aparece enlace de acceso.

## Componer la orden desde configuraciones existentes (opcional)

Si todavía no tienes `orden.json`, abre **Opcional: componer una orden desde
configuraciones existentes** antes del paso 1. Usa el mismo compositor exacto
que el CLI; no hay un segundo algoritmo de mapeo ni una herramienta nativa.

- Selecciona el JSON de cierre con las claves exactas `contract,mappings` y el
  JSON de los siete campos de control de viñeta. No uses informes, previews,
  perfiles estructurales o recibos como si fueran un contrato actual. La
  pantalla muestra nombres/roles **ya declarados por esos mapeos**, en el
  orden de sus claves, no asigna campos ni roles por nombre/extension.
- Selecciona todos los originales (incluye los tres CSV de registro, pares
  PDF/DXF y vínculos cambio/lámina). Elige manualmente cuáles PDF/DXF son
  dibujos de la orden y los nombres de los tres CSV; no se autoeligen. Declara
  ID nuevo y propósito actual o sintético DEMO. Escribe de nuevo el
  responsable y referencia actuales exactamente coincidentes con el contrato
  aportado; no se prellenan ni se hereda aprobación. Declara explícitamente
  la lista de obligaciones nativas pendientes (también si está vacía), con
  rol, fuente, referencia y razón. Reconfirma al cambiar alcance/configuración.
- **Revisar candidata de composición** calcula identidades de bytes y valida
  que archivos, registro/vínculos y declaración coincidan. Es una vista previa
  de la orden, no un plan de ejecución. Muestra candidata JSON íntegra y
  selección exacta, con la huella de confirmación. No analiza originales
  nativos ni ejecuta trabajadores/documentos. Puedes descargar selección JSON
  para conservarla junto con ambas configuraciones y los originales.
- Marca la confirmación de **sólo composición**, luego **Componer orden exacta
  confirmada**. Se recomputa la candidata desde las mismas declaraciones y
  fuentes; cualquier diferencia requiere nueva revisión. Descarga la orden
  JSON (exacto esquema existente) o pulsa expresamente **Seleccionar esta orden
  y originales para preparar plan**. Esta última acción sólo coloca los bytes
  confirmados en el paso 1 del portal, aún debes preparar el plan, revisarlo y
  confirmar la ejecución en una segunda instancia. No se llama automáticamente
  al plan, escritor ni aprobación. Cambiar declaraciones o archivos invalida
  candidata, confirmación y orden; si cargaste esa orden en el paso 1, también
  invalida su plan/consentimiento. El rol nativo pendiente sigue bloqueando el
  paquete combinado incluso si un CSV independiente es literal.

Composición reutiliza la admisión única y controles de origen/bearer del
portal. Framing binario exacto: configuración de cierre hasta 512 KiB, gate
hasta 64 KiB, selección hasta 64 KiB, inventario de transporte nombre/tamaño/SHA
hasta 32 KiB, fuentes exactas hasta 32 MiB; se coteja el inventario y presupuesto
antes de leer fuentes. Preview máximo 1 MiB y orden hasta 512 KiB. La entrada no
se escribe a disco. El CLI conserva sus comprobaciones adicionales de ruta,
inodo, enlaces y publicación privada y utiliza el mismo núcleo puro de
composición. La detección de etiquetas DEMO no autentica declaraciones reales.

QA: `PYTHONPATH=backend:backend/tests python -m pytest -q backend/tests/test_documentary_work_order_composer.py backend/tests/test_local_portal_composer.py`;
`python scripts/smoke_local_portal_composer.py --orion-dir /ruta/autorizada/operator`.
Se usa LUMEN ficticio real del repositorio para comparar candidata/orden
exacta con ejecución independiente del compositor puro y luego plan/paquete
exactos; ORIÓN ficticio local autorizado confirma que un CSV independiente no
elimina la obligación nativa pendiente. No se publican originales ORIÓN.

## Entregar al proyecto existente sin conectar el portal

El operador local no inicia una sesión remota ni se conecta a un proyecto.
Al terminar una ejecución comprobada, conserva el ZIP y el **recibo de
orden documental exacto** (ambos descargados por decisión explícita). En la
cartera de proyectos normal, abre el proyecto y requisito/revisión al que
corresponden. Elige **Inspeccionar recibo JSON → Verificar paquete del
agente (ZIP + recibo)** y selecciona manualmente esos dos archivos.

La pantalla valida la estructura/digest del recibo de ejecución y su SHA de
ZIP, reproduce realmente el paquete por la ruta de replay ya existente de la
aplicación (42 MiB; la selección del recibo de hasta 64 KiB se coteja en el
navegador) y compara las huellas de expediente/replay y los conteos pendientes.
El navegador verifica independientemente todos los miembros exactos del ZIP
contra la respuesta de replay. No se envían orden, plan, ni fuentes originales
PDF/DXF del control; el ZIP de cierre anidado puede incluir el DXF fuente de
atributos que ya contenía el cierre. No se infiere autenticidad, vigencia,
identidad de quien ejecutó, relación al requisito ni revisión de contenido.
Las huellas de orden, plan y confirmación siguen siendo declaraciones del
recibo sin los originales necesarios para reejecutarlos. Una declaración
coherente de esas huellas podría ser inventada: este paso no la autentica.

Si coincide, declara expresamente que corresponde al requisito y revisión
seleccionados y pulsa **Adjuntar recibo del agente como recibido**. Se conserva
únicamente el nombre, tamaño, revisión y SHA del recibo exacto en el requisito
como **recibido sin revisar**; guarda el ZIP y recibo originales aparte. Puedes
descargar también la constancia JSON de replay real o adjuntar el ZIP mediante
la acción general de evidencia si tu expediente lo requiere. No se adjunta
nada automáticamente, no modifica otros requisitos, sesión de entrega,
aplicabilidad, revisión, aprobación o presentación. Cambiar cualquiera de
los archivos o salir del requisito invalida la verificación pendiente.

Este flujo reutiliza las rutas normales de la aplicación; no añade endpoint,
proxy, enlace con el proceso del portal ni arranque por defecto. Sólo selecciona
archivos que tengas autorizado compartir con la aplicación donde abrirás el
proyecto. QA actual: `python scripts/smoke_agent_dossier_handoff.py` después de
compilar frontend. Usa salida real del runner ficticio LUMEN, replay de ZIP
real, recibo/hashes rehasheados contradictorios, respuesta stale en vuelo,
cambio de archivo homónimo, confirmación manual y adjunto recibido sin revisión.

## Modo separado: primera producción nativa desde IFC

En el mismo lanzamiento explícito, despliega **Primera producción de planos
desde IFC nativo · modo separado**. No reutiliza la autorización de un cierre
documental. Carga una orden existente `drawing-production-work-order/v1` preparada por el operador según
[DRAWING_PRODUCTION_WORK_ORDER](DRAWING_PRODUCTION_WORK_ORDER.md) y todos los
IFC más la plantilla DXF exactos. El navegador verifica los nombres, tamaños
y SHA-256; el servidor los vuelve a comprobar antes de procesar. La entrada
total se limita a 32 MiB, incluso si el CLI admite más. Usa bytes JSON
canónicos de Python para los números (la interfaz no los redondea ni
reescribe).

### Composición local guiada opcional

Antes de seleccionar la orden, abre **Inventariar IFC/DXF y componer una orden
de dibujo**. Elige 1–6 IFC y una plantilla DXF explícitos (máximo 32 MiB
agregados, 16 MiB por IFC, 15 MiB por DXF). El inventario read-only enumera
GUID/STEP de niveles, origen/unidad observados y candidatos de viñeta
(INSERT, layout, tags y handles). No selecciona niveles por nombre o elevación
ni confirma alineación. Elige modo bloque, plano o bloque+papel; para papel
plano/combinado selecciona layout/capas observados (máximo ocho en combinado)
y vuelve a inventariar. Los handles observados se muestran sin elegirlos.

Edita el JSON de decisiones o importa uno explícito conforme a
[DRAWING_ORDER_COMPOSER](DRAWING_ORDER_COMPOSER.md), donde está la sintaxis
completa. El borrador inicial sólo copia las identidades de fuente ya
seleccionadas y deja decisiones pendientes: declara una especialidad
distinta por IFC (incluida arquitectura), los vínculos GUID/STEP para cada
nivel, cortes, bandas, escala, papel, campos, perfil por lámina, áreas de
reserva/viewport, y en modo combinado también handles seleccionados y
excluidos. **No admite fuente IFC de especialidades mixtas en esta versión.**
Los faltantes se muestran como rutas exactas, nunca se completa un valor
por similitud. La interfaz es un editor explícito, no un asistente de diseño.

Revisa la vista previa de composición de plantilla y todas sus láminas,
confirma su huella exacta separadamente y descarga la orden JSON. Sólo con
**Seleccionar orden y originales para el plan de dibujo** pasa la orden al
flujo siguiente, sin ejecutarlo. Cualquier cambio en archivos, selección de
papel o texto de decisiones invalida la composición anterior. El servidor
relee inventario y originales para la composición confirmada, sin fuente
implícita ni aprobación. Los tres endpoints nuevos viven sólo en el portal
local (`/drawing-inventory`, `/drawing-compose-preview`, `/drawing-compose`),
con idéntica admisión única, autenticación, encuadre exacto y límites de
memoria; cada IFC se inventaría secuencialmente bajo su límite de 90 s y
cada llamada CAD bajo su límite vigente de 120 s. Un caso mayor o con varias
capas puede demorar minutos, incluso después de cancelar; no se promete
latencia global ni se publica resultado parcial.

### Plan y generación separados

1. **Preparar plan de dibujo de sólo lectura:** muestra identidad declarada
   de niveles, corte/banda, láminas, omisiones y advertencias. Lee el JSON
   completo; un plano bloqueado jamás habilita una generación parcial.
2. Confirma explícitamente el **plan exacto** y genera los borradores
   DXF/PDF. El coordinador reproduce los pasos mediante los trabajadores
   nativos ya limitados y devuelve el ZIP junto con el mismo recibo de
   verificación generado durante la ejecución. No se vuelve a ejecutar
   el verificador sólo para devolver ese recibo. El ZIP de dibujo del
   portal se limita a 32 MiB; si excede ese tamaño no se publica resultado
   y corresponde trabajar con el CLI dentro de sus propios límites.
3. Descarga explícitamente el ZIP, plan y recibo. El navegador comprueba
   digest canónico exacto (incluye números Python sin coerción), orden,
   archivo de plan, fuentes, láminas/firmas, conteos y bytes exactos del
   ZIP; **no relee geometría ni sustituye la comprobación CAD/PDF**. Para
   comprobar la salida de forma independiente, usa
   `python scripts/drawing_production_work_order.py verify orden.json ./fuentes --plan plan-dibujo.json --confirm SHA_PLAN --artifact borradores-dibujo.zip --output recibo-reverificado.json`
   con los originales y confirmación exactos.

No se verifica completitud geométrica, alineación, diseño, apariencia de
impresión, píxeles, normativa, firma ni aprobación profesional. El alcance
sigue siendo borrador para revisión; no emite, presenta ni cambia estado de
proyecto. No se crean archivos de usuario en el servidor. El portal conserva
los límites existentes por trabajador y el límite de memoria del
coordinador; no promete duración global, carga máxima ni rendimiento.
Los puntos `/drawing-plan` y `/drawing-execute` existen sólo en este
servidor local; comparten autenticación, origen, enmarcado binario,
admisión única y retención hasta terminar el envío/cancelación con la
composición y el cierre documental existentes. La UI no guarda fuentes,
plan, credencial ni recibos en almacenamiento del navegador.

### Lectura independiente del ZIP de dibujo en navegador

Antes de mostrar o descargar un resultado de dibujo, el navegador verifica
el directorio ZIP y miembros locales exactos (sin rutas ajenas, duplicados,
datos ocultos ni expansión fuera de límites), CRC, huellas SHA-256 de todos
los PDF/DXF y manifiesto, el registro de láminas regenerado, el alcance
exacto del plan/recibo, los digests de los informes de fuente y los campos
de viñeta y emisiones declaradas. No abre IFC/DXF/PDF para verificar su
contenido ni reemplaza la verificación nativa del trabajador. Si el
navegador no admite descompresión DEFLATE acotada o no puede preservar
la representación numérica exacta de Python, no ofrece el ZIP: usa el
operador CLI con la misma confirmación, no una validación más débil.
El smoke de portal reutiliza un borrador sintético genuino y rechaza
respuestas rehasheadas (ZIP no válido, hash de miembro falso, registro
alterado/ausente, ruta extra y declaraciones de alcance contradictorias);
la cuenta numérica no puede redondearse para aceptar una métrica falsa.

### Holdout licenciado real en launcher local

Repetición secuencial de OpeningDesign Aalseth A, **CC BY-SA 4.0**, equipo
completo del proyecto, [atribución](https://github.com/OpeningDesign/Aalseth_Residence/blob/master/README.md)
y [revisión de fuente](https://github.com/OpeningDesign/Aalseth_Residence/tree/b39c36248d0c167eaf014ea25ca3af12ad074e17).
Con el launcher explícito local limitado a 3 GiB y Chromium móvil 390×844,
seleccionamos el IFC exacto de 16.368.508 bytes y viñeta ficticia. Plan
27,41 s; ejecución y recibo 33,92 s; replay independiente posterior
28,67 s, con el launcher cerrado. Una lámina, dos artefactos y 3.417
ocurrencias nativas verificadas; ZIP 149.009 B, recibo 2.643 B. Recibo
descargado idéntico al de la comprobación independiente, fuente exacta sin
cambios, sin almacenamiento en navegador ni envío externo. Sólo un corte
architectónico explícito, no cobertura completa ni aprobación. Tiempos
de máquina local, no ahorro humano. Resultado agregado sin originales ni
artefactos: `scripts/benchmark_results/drawing_portal_licensed.json`.
Para repetir con la fuente licenciada exacta, Playwright y Chromium:
`python scripts/benchmark_drawing_portal_licensed.py /ruta/A.ifc`.

En la composición ordinaria de dibujo, el navegador también coteja el
inventario y diagnóstico con las formas y límites esperados y conserva las
representaciones numéricas exactas de Python. Antes de habilitar la
confirmación, reconstruye la orden candidata sólo desde las decisiones
locales explícitas, las identidades medidas de los originales y la receta
de viñeta exacta; coteja los campos/handles elegidos, cada layout declarado,
las huellas de geometría de plantilla y receta y la partición combinada de
papel. Un digest de candidata del servidor por sí solo no autoriza una
orden distinta con las mismas fuentes. La confirmación sigue siendo previa
al plan, sin autenticación ni verificación de geometría. El servidor
reproduce siempre inventario y composición independientemente.

Si una orden compuesta ya se trasladó al operador de dibujo, un cambio de
original, inventario o decisión en el compositor revoca aquella selección
y su eventual plan. Una orden seleccionada explícitamente desde archivo en
el operador directo permanece independiente. Se rechazan en el navegador
inventarios/diagnósticos rehasheados con declaraciones adicionales,
fuentes/selección contradichas o una candidata que cambia el corte sin
cambiar los originales; el smoke local conserva la prueba con archivos
sintéticos, sin planificación automática ni datos persistidos.
