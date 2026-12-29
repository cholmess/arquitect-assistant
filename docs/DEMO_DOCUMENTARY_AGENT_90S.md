# Demo de 90 segundos · un cambio documental de oficina

**Audiencia:** coordinador de una oficina técnica o de arquitectura que recibe
registros de especialidades y planos de terceros. **Prototipo local:** no es
un arquitecto autónomo ni un SaaS público. Los 90 segundos son el guion de
presentación, con las fuentes, mapeos y ventanas preparados. No son una
medición de ejecución, productividad, ahorro o ROI. No acelerar ni ocultar
una espera real; si falla un paso, mostrar el bloqueo.

## Guion (qué mostrar y decir)

| Tiempo orientativo | Pantalla real / acción | Mensaje |
|---|---|---|
| 00–15 s | Abrir `decision-documental.txt` del ZIP público LUMEN 12. Mostrar los tres documentos y los dos planos. | «Una coordinación ficticia autorizó cambiar sólo el modelo del controlador LUM-CTRL-08, de DEMO-PRISMA-4 a DEMO-PRISMA-5. El cuadro, la cotización y las especificaciones deben coincidir. No autoriza cambios de cantidad, diseño ni instalación». |
| 15–35 s | Mostrar la orden estructurada declarada (campos, alias, unidad y fuentes exactas con SHA). Ejecutar o mostrar los resultados reales de ambos comandos `plan` del apartado siguiente. | «El operador relee todos los documentos; el plan no escribe copias. Tres propuestas literales y dos pares de metadatos coincidentes son acciones verificables. En la variante con vínculo de impacto sin declarar, aunque esas comprobaciones coincidan, la orden queda bloqueada. No se inventan vínculos ni se oculta el pendiente». |
| 35–50 s | Revisar los valores y roles del plan válido; introducir su confirmación exacta y ejecutar `execute`. Mostrar el ZIP devuelto o su recibo real. | «Sólo confirmada esta revisión exacta, el operador genera las copias y el expediente, y reproduce independientemente el paquete. No modifica originales ni presenta una emisión. Un plan bloqueado no produce ZIP combinado». |
| 50–70 s | En la aplicación local, `/expediente-cambio` → “Trabajar con un paquete de revisión archivado (opcional)” → seleccionar el ZIP → “Reproducir paquete archivado”. | «Se conserva evidencia exacta y portable. La pantalla dice “Paquete reproducido: revisión humana pendiente”. No hay sesión de proyecto modificada por reabrir este archivo». |
| 70–90 s | Mostrar el PDF original, página 1, LUM-E101 rev. D y su llamada LUM-CTRL-08 **DEMO-PRISMA-4**, aún antigua. En el proyecto ficticio, mostrar el expediente **Recibido · sin revisar** y la revisión profesional de contenido pendiente. | «El título sí coincide; el cuerpo no. El hallazgo de contenido es una observación humana de este ejemplo, no una detección del control de viñeta. El arquitecto decide y documenta las correcciones; recibir un recibo no es revisar ni aprobar». |

## Preparación reproducible (fuera del tiempo del guion)

1. Usa un checkout revisado con el operador local descrito en
   [DOCUMENTARY_WORK_ORDER](DOCUMENTARY_WORK_ORDER.md), la aplicación
   ejecutada sólo en loopback siguiendo [LOCAL_PILOT](../LOCAL_PILOT.md) y
   un entorno Python Linux con las dependencias de desarrollo del proyecto.
   No uses datos reales. No se necesita habilitar el servidor de workspace,
   una cuenta remota ni un portal de agente.
2. Descarga [LUMEN 12](../frontend/public/examples/office-from-scratch/lumen-prueba-oficina.zip),
   también disponible desde `/caso-entrega`. El ZIP público contiene ocho
   fuentes originales ficticias, sin una solución preparada. Para esta
   presentación (no para un ensayo ciego), el siguiente comando materializa
   la receta explícita LUMEN de las pruebas públicas del repositorio. Los
   mapeos fueron declarados al preparar la demo; el agente no los dedujo.
   Prepara dos directorios privados nuevos, con los mismos originales
   exactos. Sólo la **declaración derivada** de vínculos del caso bloqueado
   se sustituye por una fila pendiente; no cambia ningún original.

   Desde la raíz del repo:

   ```bash
   umask 077
   DEMO="$(mktemp -d)"
   PYTHONPATH=backend python - "$DEMO" <<'PY'
   import copy, json, sys
   from pathlib import Path
   from app.core import documentary_work_order as op
   from tests.test_documentary_work_order import lumen
   from check_office_from_scratch import verify, STATIC_ZIP

   root=Path(sys.argv[1])
   raw, files=lumen()  # receta pública de prueba; no entrada arbitraria
   order=json.loads(raw)
   blocked=copy.deepcopy(order)
   blocked["work_order_id"]="LUMEN-sin-vinculo"
   missing=b"canonical_id,field,sheet_id,sheet_revision\nLUM-CTRL-08,modelo_controlador,,\n"
   blocked["sources"]["change_sheet_mapping"]={"name":"mapping.csv",**op.ident(missing)}
   for name,definition,sources in (
       ("lista",raw,files),
       ("bloqueada",op.canonical(blocked),{**files,"mapping.csv":missing}),
   ):
       folder=root/name
       (folder/"fuentes").mkdir(parents=True)
       (folder/"orden.json").write_bytes(definition)
       for filename,data in sources.items():
           (folder/"fuentes"/filename).write_bytes(data)
   originals=verify(STATIC_ZIP.read_bytes())
   for filename in ("LEEME-PRUEBA.txt","decision-documental.txt"):
       (root/filename).write_bytes(originals[filename])
   print(root)
   PY
   ```

3. Ejecuta las dos **lecturas** y abre ambos JSON completos. No hay copias
   modificadas en este paso:

   ```bash
   python scripts/documentary_work_order.py plan "$DEMO/bloqueada/orden.json" "$DEMO/bloqueada/fuentes" --output "$DEMO/bloqueada/plan.json"
   python scripts/documentary_work_order.py plan "$DEMO/lista/orden.json" "$DEMO/lista/fuentes" --output "$DEMO/lista/plan.json"
   ```

   El resultado esperado del caso bloqueado es
   `blocked_manual_review_required` (sin vínculo de impacto confirmado).
   El caso listo declara `ready_for_exact_derivative_confirmation`, tres
   propuestas, dos coincidencias de metadatos, dos vínculos y
   `human_drawing_content_review: manual_required`. Ambos declaran
   `derivative_written: false`. Esto describe el alcance verificable, no
   aprobación.

4. **Sólo después de leer el plan completo y confirmar su alcance ficticio,**
   copia el SHA de confirmación devuelto por el comando de plan válido:

   ```bash
   read -r -p "SHA del plan exacto revisado: " CONFIRMACION
   python scripts/documentary_work_order.py execute "$DEMO/lista/orden.json" "$DEMO/lista/fuentes" --plan "$DEMO/lista/plan.json" --confirm "$CONFIRMACION" --output "$DEMO/lista/paquete-revision-documental.zip"
   ```

   El comando no sobrescribe archivos existentes. Su resultado esperado
   es `human_drawing_review_required`, cero planos revisados por el
   operador, sin aprobación ni presentación. Un cambio de fuente, orden o
   plan requiere una nueva lectura y decisión; no reutilices una
   confirmación anterior. El paquete **no incorpora** los PDF/DXF originales
   del control. Conserva los originales aparte.

5. Para el final en la aplicación, extrae sólo el recibo del ZIP
   generado, en una nueva carpeta de demo (no edites su JSON):

   ```bash
   python - "$DEMO/lista" <<'PY'
   from pathlib import Path
   import sys, zipfile
   p=Path(sys.argv[1])
   with zipfile.ZipFile(p/"paquete-revision-documental.zip") as archive:
       (p/"expediente-cambio.json").write_bytes(archive.read("expediente-cambio.json"))
   PY
   ```

   En `/proyectos`, crea «LUMEN 12 · demostración ficticia», selecciona
   **Cambio documental acotado**. En el requisito «Expediente exacto del
   cambio», asigna responsable ficticio y una revisión declarada de demo.
   Indica tu nombre declarado, pulsa «Inspeccionar recibo JSON», selecciona
   el archivo exacto extraído, inspecciona y pulsa «Adjuntar como recibido».
   No confirmes aplicabilidad, revisión de contenido ni presentación
   automáticamente. El plan de trabajo del proyecto mantiene las
   decisiones humanas pendientes y el recibo se registra sólo como
   evidencia recibida. Reabrir el ZIP en la herramienta de expediente,
   adjuntar su recibo al proyecto y revisar el plano original son tres
   acciones distintas.

## Qué demuestra y qué falta

- Demuestra una tarea documental acotada, con preflight de lectura,
  abstención por bloqueo, confirmación exacta y copias verificadas
  mediante los adaptadores existentes. El CLI usa trabajadores locales,
  no un modelo de conversación, un nuevo portal de agentes ni una cola remota.
- En el PDF LUM-E101 la discrepancia antigua permanece intencionalmente
  visible. La lámina LUM-E602 rev. B ya muestra DEMO-PRISMA-5; el registro
  independiente LUM-EQ-09 con el valor antiguo no debe cambiarse.
- No demuestra detección general de contenido CAD/PDF, diseño, cálculo,
  cumplimiento normativo, aprobación profesional, identidad autenticada,
  cobertura de documentos reales ni ahorro. Para medir valor de oficina
  hacen falta tareas independientes reales autorizadas, tiempo humano de
  preparación/revisión, retrabajo y una comparación con el flujo habitual
  de la oficina; no extrapolar de esta demo sintética.

## Alternativa de operador local

El mismo esquema de orden puede prepararse con el
[compositor explícito](DOCUMENTARY_WORK_ORDER.md#preparar-una-orden-sin-calcular-hashes-manualmente);
no hereda autorizaciones. La
[interfaz local opcional](LOCAL_DOCUMENTARY_WORK_ORDER_PORTAL.md) permite
seleccionar la orden exacta y los originales, leer y descargar el plan, y
confirmar la ejecución separadamente. Requiere un lanzamiento explícito
en loopback de operador confiable. Ambos caminos usan el mismo ejecutor
acotado; no son una activación pública ni cambian el límite de revisión humana.
