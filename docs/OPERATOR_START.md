# Empezar como coordinador de un proyecto

Esta guía separa lo que el sistema **produce y comprueba** de lo que todavía
debe decidir y revisar el profesional. No es una automatización de diseño
técnico ni un procedimiento oficial de emisión.

## Elige el trabajo real, no la herramienta

| Necesitas | Empieza por | Salida comprobable |
| --- | --- | --- |
| Crear la carpeta, definir mínimos y responsables, ver el estado de varios proyectos | Cartera / Proyectos | Dashboard, checklist adaptable, Kanban, calendario, historial y reporte de avance declarado |
| Cambiar un dato de equipo aprobado en documentos independientes | Flujo de entrega → Cierre de cambios, o agente documental local | Plan exacto, copias de registros compatibles, evidencias y bloqueos, expediente recibido para revisión |
| Preparar una primera lámina nativa desde modelos IFC autorizados de distintas especialidades | Operador local → Inventario y composición de dibujo → plan | DXF editable y PDF del alcance explícito, con fuente y recibo exactos |
| Preparar varias vistas desde **un mismo IFC mixto** autorizado | Operador local → Vistas IFC declaradas de una sola fuente | Borradores DXF/PDF separados, con selección explícita, fuente única, contexto, exclusiones y omisiones; opcionalmente Tags literales existentes elegidos por el operador |
| Preparar un borrador **parcial** desde un IFC mayor o cuya extracción completa se bloquea | [Portal local de selección parcial](LOCAL_LARGE_SELECTED_IFC_PORTAL.md) o [CLI local](LARGE_SELECTED_IFC_GEOMETRY_PREPARATION.md) | Una vista parcial DXF/PDF, selección y omisiones explícitas, recibo independiente destinado a revisión; límites separados, no planta completa |
| Explorar factibilidad comercial declarada antes de crear un expediente | [Plus experimental](EDIVETRA_PLUS_EXPERIMENTAL.md), separado y deshabilitado por defecto | Escenario conceptual, fuentes públicas acotadas, geometría no constructiva y transición explícita al expediente |
| Comparar emisiones o verificar rótulos, vínculos o textos | Herramientas de coordinación y control de entrega | Evidencia de diferencias, revisión requerida y referencias; no implica corrección o conformidad |
| Contrastar la asignación de recinto declarada para una ocurrencia de especialidad (experimental) | [CLI local de pertenencia IFC entre dos fuentes](AUTHORED_ROOM_ASSIGNMENT_CHECK.md) | Coincidencia/diferencia de relación directa declarada o abstención; pares de recinto explícitos, no ubicación física ni revisión de diseño |
| Registrar una recepción o revisión | Expediente del proyecto | Recibo exacto recibido; revisión humana y presentación siguen siendo decisiones separadas |

La cartera organiza el trabajo: no conserva automáticamente los originales
ni verifica aprobación profesional. Los flujos locales generan copias y
recibos privados por decisión expresa. Conserva sus archivos en el sistema
autorizado de la oficina.

## Primer recorrido: ficticio, sin datos privados

1. Arranca el perfil de [piloto local](../LOCAL_PILOT.md) y abre Proyectos.
2. Crea un proyecto real o selecciona la demostración ficticia, sin
   confundir el ejemplo con una aprobación o un proyecto del cliente.
3. Para probar un cambio documental, usa los archivos ficticios LUMEN del
   [recorrido de oficina](PILOTO_OFICINA_PRIMER_CAMBIO.md). También puedes
   seguir el [recorrido del agente documental](DEMO_DOCUMENTARY_AGENT_90S.md), el
   [recorrido Patio Norte A→B→C](PATIO_OPERATOR_QUICKSTART.md) para combinar
   cierre literal, láminas mixtas, comparación y recepción, o el
   [ejercicio ordinario de dos IFC y viñeta](ORDINARY_NATIVE_TRAINING.md). Para probar
   láminas nativas desde un IFC mixto, crea los [insumos de entrenamiento
   ficticios](MIXED_NATIVE_TRAINING.md); no contienen órdenes aprobadas
   ni planos generados, y los ejemplos requieren confirmación explícita.
4. Para operar trabajos exactos en el mismo equipo, pide a TI preparar y verificar
   [el entorno local una vez](LOCAL_OPERATOR_ADMIN_PREFLIGHT.md); luego inicia expresamente el
   [portal local](LOCAL_DOCUMENTARY_WORK_ORDER_PORTAL.md). El portal no está
   habilitado automáticamente en la aplicación ni se conecta a proyectos
   remotos. El límite de fuentes del portal ordinario es 32 MiB; las herramientas
   independientes tienen sus propios límites. El portal parcial dedicado es
   independiente, opt-in, con requisitos de recursos y límites explícitos. No compartas el enlace de
   acceso local ni lo uses por proxy.
5. Revisa el plan de sólo lectura. Si la decisión declarada, las fuentes
   exactas o las verificaciones no son suficientes, el agente se detiene y
   muestra pendientes. La confirmación del plan sólo permite preparar
   derivados para revisión profesional.
6. Conserva los originales autorizados y descarga las copias y recibos en
   una carpeta de la oficina. Para un expediente documental compatible, usa
   la [recepción explícita del paquete del agente](LOCAL_DOCUMENTARY_WORK_ORDER_PORTAL.md)
   en el requisito correspondiente. No se establece revisión o presentación
   automáticamente.

## Antes de usar un proyecto real

- Confirma permisos, custodios y formato de cada fuente. Revisa la
  [compatibilidad de piloto](PILOT_SOURCE_COMPATIBILITY.md), incluyendo las
  limitaciones de DWG, fórmulas, exportaciones y plantillas. Puedes preparar
  un [diagnóstico de ingreso por lote](OFFICE_SOURCE_READINESS.md),
  con lista explícita de fuentes/roles/permisos y motivos de bloqueo,
  sin leer originales no autorizados ni declarar elegibilidad técnica.
- La viñeta de oficina debe ser compatible, seleccionada explícitamente
  y revisada por quien la protege. Si combina bloque editable y geometría
  de papel, consulta el [modo combinado](COMBINED_NATIVE_STATIONERY.md).
  Al repetir con los **mismos bytes exactos** de la plantilla, puedes exportar
  y reaplicar explícitamente un perfil neutral de papelería en los asistentes
  [ordinario](DRAWING_ORDER_COMPOSER.md) o [mixto](MIXED_NATIVE_RECIPE_COMPOSER.md).
  Reutiliza sólo mapeos y coordenadas revisables, no decisiones del proyecto,
  vistas, fuentes, escala ni permisos; todas las confirmaciones actuales
  y el plan separado siguen siendo necesarios. Una plantilla cambiada requiere
  un inventario y decisiones nuevos.
  El producto no repara silenciosamente dibujos ni modifica los originales.
- Si una fuente IFC supera el límite ordinario o el motor de geometría completa se bloquea, usa solo el [flujo parcial local separado](LARGE_SELECTED_IFC_GEOMETRY_PREPARATION.md), que requiere elegir ocurrencias y declarar vista/viñeta explícitamente. Verifica el alcance y el propósito parcial visible antes de adjuntar su recibo; el inspector no vuelve a leer fuentes ni recupera las omisiones del plan. No recortes ni reescribas el IFC para aparentar que cumple el límite.
- Un agente externo autorizado puede usar la [interfaz local de preparación JSON-RPC](LOCAL_AGENT_JSONRPC.md), que no abre fuentes ni ejecuta/exporta/autoriza. La confirmación humana y los flujos exactos de producción siguen separados.
  La [búsqueda de plantillas abiertas](OPEN_STATIONERY_SEARCH.md) todavía no
  encontró una papelería genuina que demostrara compatibilidad; se necesita
  una plantilla real autorizada para medir el piloto.
- Si tienes un modelo mixto, declara las vistas, cortes/bandas, ocurrencias
  exactas y contexto; la clasificación técnica no se deduce. Para una
  etiqueta de equipo, selecciona el Tag literal existente y declara su
  posición y altura. El sistema no infiere ni diseña instalaciones.
  Consulta [vistas y borradores nativos](DECLARED_IFC_NATIVE_DRAFTS.md). El
  [compositor explícito de receta mixta](MIXED_NATIVE_RECIPE_COMPOSER.md)
  permite preparar un único bundle local a partir de inventarios y una
  selección revisada antes del plan separado; no elige elementos ni genera
  un plano por sí solo.
- Mide el tiempo activo de preparación, revisión, corrección y excepción,
  además del tiempo de máquina. Usa el [protocolo de evaluación](../PILOT_EVALUATION.md).
  No hay todavía validación comercial ni equivalencia con una emisión
  profesional; las pruebas sintéticas y fuentes públicas licenciadas no
  sustituyen un piloto real con archivos y revisión autorizados.

Un caso con fuentes no compatibles no es un fallo que el operador deba
ocultar o sortear: registra qué falta, quién debe proporcionarlo y la
evidencia del bloqueo. El profesional decide si el alcance generado es útil
para continuar el trabajo y qué debe corregirse en sus herramientas nativas.
