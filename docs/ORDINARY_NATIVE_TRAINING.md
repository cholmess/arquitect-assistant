# Práctica guiada ordinaria: tres fuentes sintéticas, sin JSON preparado

**No es un caso de cliente, diseño de instalaciones ni emisión profesional.**
El generador crea un IFC4 de arquitectura (muro de enseñanza), otro IFC4 de
alcantarillado (sólido de enseñanza de un segmento de tubería), una viñeta
editable DXF A3 y un encargo de oficina en lenguaje natural. Los dos IFC tienen
identidades de origen distintas, planta propia y coordenadas declaradas en el
mismo marco sintético. No se calcula ninguna instalación ni se infiere su
diseño. La fuente conserva GUIDs sintéticos estables y metadata fija; en las
versiones de escritor fijadas por el proyecto las fuentes se reproducen byte
por byte. Siempre valida los bytes de tu propio ejercicio; no copies
inventarios o huellas de otro caso.

## Coordinador en el operador local

1. En la aplicación principal, abre **Preparar borradores de planos IFC en el operador local** y descarga **dos IFC y viñeta (ZIP)**. Descomprime localmente en una carpeta nueva. La descarga ofrece los cuatro originales del generador sintético público; no selecciona ni sube fuentes, no abre el operador y no hereda permisos.

   Alternativamente, para regeneración por TI, pide que prepare el [entorno Python local revisado](LOCAL_OPERATOR_ADMIN_PREFLIGHT.md).
   Desde el repositorio y con el intérprete del entorno verificado, crea una
   carpeta nueva bajo un padre local existente:

   ```sh
   python -I -B scripts/generate_ordinary_native_training.py --out /tmp/aurora-ordinario
   ```

   El generador no lee archivos privados ni ejecuta herramientas de
   inventario, composición, generación o reemisión. El directorio es privado
   0700 y sus cuatro archivos 0600; nunca sobrescribe y rechaza rutas enlazadas.
   Sólo contiene `arq-aurora.ifc`, `san-aurora.ifc`, `papel-aurora.dxf` y
   `ENCARGO.md`. No existen elecciones JSON, órdenes, planes, confirmaciones,
   recibos ni planos generados. No hay modo de ejemplos preconfigurados.
2. Abre el [portal local opt-in](LOCAL_DOCUMENTARY_WORK_ORDER_PORTAL.md) sólo en
   el mismo equipo, con el enlace de sesión local que TI proporciona. Lee
   `ENCARGO.md`. En **Primera producción de planos desde IFC nativo**,
   abre la opción para inventariar y componer la orden. Selecciona las dos
   fuentes IFC y la plantilla DXF separada. Usa los controles del formulario
   guiado, no el editor JSON avanzado. Cada archivo tiene una única
   especialidad declarada; no uses la opción de vistas mixtas.
3. Elige explícitamente roles, nivel observado por archivo, marco declarado,
   papel/escala, corte/banda, ausencia de etiquetas de recintos y los datos
   de cada lámina según el encargo. Elige bloque de papel OFFICE en A3,
   rótulo DOCUMENT y campos ID/REV/SCALE; registra las áreas exactas.
   El inventario no decide estas elecciones por ti. Revisa candidata y
   plantilla antes de confirmar sólo la composición.
4. Descarga la orden si lo necesitas y selecciónala explícitamente con los
   originales para preparar un plan independiente. Revisa alcances,
   geometría seleccionada, omisiones y campos; confirma únicamente la
   producción de borradores después de revisar el plan. Si hay bloqueo
   no lo resuelvas inventando selecciones ni eliminando obligaciones.
5. Descarga los dos DXF/PDF y recibo exacto de la salida de borrador y
   conserva sus originales. El criterio esperado es una lámina A-101
   revisión R02 (muro) y otra S-201 revisión R03 (muro como contexto más
   sólido sanitario), ambas A3 1:50, viñeta neutral y aviso de borrador,
   sin arrastrar marcadores de muestra. La evidencia del compilador
   no sustituye el cotejo gráfico y técnico de la oficina.

La práctica demuestra la mecánica de preparación documental de dos
modelos separados. Para una sola fuente con múltiples vistas y etiquetas
literales, usa el [ejercicio mixto](MIXED_NATIVE_TRAINING.md), un flujo distinto.
Los recibos compatibles se adjuntan explícitamente como **recibidos** al
expediente, no como aprobación ni presentación; consulta el
[recorrido del coordinador](OPERATOR_START.md) y el [operador local](LOCAL_DOCUMENTARY_WORK_ORDER_PORTAL.md).
Los ejemplos sintéticos no demuestran compatibilidad de archivos reales,
tiempo humano ahorrado, ROI, calidad de diseño o aceptación comercial.

### Independent source-only ordinary operator acceptance

A separate operator received three original synthetic files and a natural
language fictional brief (no prepared decisions, plan, recipe or output).
Using only the ordinary guided browser controls, the operator inventoried
the distinct architecture and sanitary IFCs, selected each observed storey's
GUID/STEP, declared the common frame and section/band in normalized SI
metres, entered distinct sheet codes/revisions and selected native template
fields and paper regions. After separate composition and plan confirmations,
the operator downloaded two DXFs, two PDFs and an exact receipt. Independent
ordinary IFC, DXF and PDF readers checked both selected geometry envelopes
and complete source-bound emitted lines (eight architecture lines; twelve
sanitary including eight explicit architecture context lines), source
identity, native stationery, distinct revisions and physical A3 1:50
viewport. Both PDFs were visually inspected within the fictional brief; all
source bytes were unchanged, and no professional approval was declared.
The raw IFC units were millimetres with a 0.001 metre conversion; normalized
world geometry was in metres, not a claim of registration or alignment.
Roughly 65 successful visible control operations and 139 seconds of agent
interaction/proof were observed, including tool orchestration. These are
synthetic usability observations, **not** measured human savings or real
office acceptance. The later neutral profile supports explicit repeat
stationery reuse but still requires fresh confirmations and project choices.

### Descargas públicas reproducibles

Las descargas estáticas de práctica se construyen únicamente con los dos
generadores públicos por defecto, no con los originales o resultados de
operadores ciegos. Cada ZIP tiene exactamente cuatro miembros, orden fijo,
metadatos fijos y SHA-256 de ZIP y miembros fijados en
`scripts/check_native_training_downloads.py`. No contiene un plan u orden.
El índice de la práctica mixta sólo registra identidades y papelería
declarada con confirmaciones falsas.

```sh
# Verificar originales sintéticos estáticos sin dependencias nativas ni red.
python scripts/check_native_training_downloads.py
# Regenerar en carpeta nueva con dependencias fijadas y comprobar los bytes.
python -I -B scripts/check_native_training_downloads.py --generate /tmp/native-training-verification
# Verificar en el build SPA elegido, si ya existe.
python scripts/check_native_training_downloads.py --check-build
```

SHA-256 del ZIP ordinario (26.894 bytes):
`ae3566cd3898b22af257a0ead30957bedcd99aa65aa00df438332ff09c919ed6`.
SHA-256 del ZIP mixto (29.084 bytes):
`af898451e4e869a28ec4a8a5d5cf772808e58057c2ca47968e24faef8210dd9c`.
Los generadores sintéticos fijan metadata y orden de las declaraciones IFC
SET y clases del DXF recién creado; no se normalizan archivos de oficina.
El smoke del proxy local comprueba los bytes realmente servidos cuando se
ejecuta con el contenedor seleccionado. Descargar por sí solo no inicia ni
autoriza un trabajo.
