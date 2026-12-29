# Piloto de oficina: primer cambio documental

**Objetivo:** una prueba acotada de conciliación documental antes de la reemisión. No es un sistema de diseño de ingeniería, certificación, firma, permiso, emisión ni sustitución de la revisión profesional.

## 1. Antes de empezar

- Usa el entorno local controlado descrito en [LOCAL_PILOT.md](../LOCAL_PILOT.md). La oficina debe autorizar el acceso y custodiar sus archivos. No envíes información de clientes a terceros sin permiso.
- Para empezar sin datos privados, descarga también la **prueba de oficina LUMEN 12** (ocho originales ficticios, sin mapeos preparados) desde el flujo de entrega. El ejemplo integrado sirve para aprendizaje; la prueba independiente sirve para comprobar que puedes crear el expediente desde los archivos. Para una prueba real, el responsable debe definir un solo cambio, sus valores anterior y nuevo, unidad, ID estable o alias explícito, roles que deben actualizarse, láminas afectadas y registro de revisiones vigente. Conserva los originales.
- El motor admite únicamente estructuras nativas verificables de CSV, XLSX, DOCX y ciertos atributos DXF, además de los campos literales PDF/DXF para control. DWG no tiene escritura nativa validada. Fórmulas, identificadores ambiguos, celdas no compatibles, dibujos vectorizados o evidencia no legible pueden quedar fuera. No fuerces una coincidencia.

## 2. Crear el proyecto y delimitar el alcance

En **Proyectos**, crea un proyecto con la plantilla opcional **Cambio documental acotado**. Sus seis requisitos son una base adaptable, no una exigencia legal. Confirma los condicionales que corresponden, justifica los que no, y agrega otros según el encargo. Inicia una sesión de entrega de ese proyecto; conserva los archivos exactos en memoria temporal de la pestaña mientras trabajas.

En **Flujo de entrega**, elige el trabajo que corresponde. Un cambio sólo tabular no exige inventar láminas ni activar un alcance mayor.

## 3. Conciliar los documentos

- En **Cierre de cambios**, declara la decisión del profesional y los roles aplicables. Carga las fuentes exactas. Usa la guía de encabezados, hojas, tablas o tags observados si necesitas identificar los campos; declara el ID/alias y unidad exactos. Un perfil ya verificado permite reutilizar configuración, no aprobación ni datos de otra revisión.
- Revisa los valores propuestos, los que ya coinciden y cada bloqueo. Confirma sólo las propuestas que corresponden a la decisión clave. Si vas a continuar, elige **Descargar y conservar ZIP exacto en esta sesión**. El ZIP descargado y el retenido son los mismos bytes. Si sólo descargas, la interfaz indicará que aún falta conservarlo; puedes conservar explícitamente esa copia sin volver a generarla. No implica aprobar la documentación.
- Si el formato, los valores o la identidad no se pueden verificar, **detente en ese alcance**, resuelve la fuente o aplica la corrección manual con revisión. La falta de soporte no es una autorización para reescribir el archivo.

## 4. Controlar la emisión documental afectada

En **Control de entrega**, carga el registro vigente y los PDF/DXF de oficina exactos. Marca o importa la configuración de los campos literales de código y revisión. Una búsqueda de pares literales únicos puede ayudarte a preparar enlaces, pero confirmarlos es una acción explícita; la verificación estricta posterior sigue siendo obligatoria. Un título coincidente no demuestra que el contenido del plano incluye el cambio.

Conserva el control y el registro exactos en sesión; guarda también las salidas bajo control de la oficina.

## 5. Conciliar y archivar

En **Expediente de cambio**, selecciona los archivos de la sesión. Si necesitas recuperar un ZIP previamente descargado, conserva primero el control y registro exactos de este proyecto, selecciona el ZIP y prepara los vínculos con el registro vigente; la recuperación sólo se habilita tras releer y cotejar el recibo y confirmar explícitamente el alcance. Si cambias cualquier archivo o proyecto, debes volver a verificar. No importes archivos de otro proyecto por semejanza. Después declara explícitamente qué láminas/revisiones están vinculadas a cada cambio. Los vínculos pendientes no se convierten en resueltos por inferencia. Revisa el expediente, los bloqueos y la lista de revisión. Puedes recibir el JSON exacto en el requisito adecuado como evidencia recibida, **sin revisar ni presentar automáticamente**.

Usa **Descargar paquete de revisión** para conservar juntos el cierre, control, registro, mapeo, expediente, lista de revisión y manifiesto. Es un paquete de trazabilidad, no una emisión del proyecto ni la copia de todos los planos originales. Si más tarde cierras la sesión, puedes volver a inspeccionar el ZIP archivado y conservar su constancia recibida.

## 6. Registrar la revisión humana

El profesional inspecciona los planos/documentos originales en sus herramientas, resuelve discrepancias y registra su evidencia real. Desde Expediente, **Declaraciones humanas por lámina archivada** permite elegir el ZIP exacto y declarar responsable, fecha, decisión, nota y las referencias de evidencia dentro del alcance. Es posible dejar una corrección o un pendiente explícito; el producto no autentica responsable, no verifica la nota ni relee los originales.

Descarga el recibo y las declaraciones originales exactas. Puedes adjuntar el recibo como evidencia **recibida**; el responsable decide por separado el estado de revisión del requisito, y la aprobación/emisión sigue su proceso contractual fuera de la aplicación.

## 7. Verificar el volumen realmente elegible antes de medir ROI

En cuatro episodios reales consecutivos de dos proyectos, el responsable debe congelar el inventario completo de hechos × roles obligatorios **antes de ver los resultados**. Distingue:

- **D:** fuente nativa que el producto admite exactamente en el alcance declarado.
- **E:** exportación literal ordinaria, autorizada por el autor, obtenida con su herramienta habitual; añade evidencia de origen y cotejo de IDs, unidades y valores.
- **M:** manual o formato no verificable; no omitir ni volverlo elegible por reescritura artificial.
- **P:** permiso/original ausente; no cargar ni inferir.

El ensayo de elegibilidad no es una medición de ahorro ni de calidad final. Registra tiempo activo de preparación y mapeo, incluidos exportación y cotejo. No sustituir fórmulas/IDs, copiar manualmente valores a una tabla artificial, ocultar roles ni relajar límites para hacer pasar una muestra. Como puerta prospectiva, buscar al menos tres de cuatro episodios con todos los roles obligatorios exportables, 20 hechos distintos, cobertura elegible ≥80% en el universo completo y preparación repetida ≤10 minutos y ≤20% del tiempo activo del flujo normal. Estos umbrales son criterios de refutación, no resultados observados. Si no hay exportaciones ordinarias repetibles, no afirmar automatización de la producción; delimitar verificación manual o detener el piloto.

## 8. Repetir y evaluar

Guarda copias del expediente, perfiles, recibos y respaldo de proyectos en el almacenamiento autorizado de la oficina. La cartera conserva metadatos, referencias y estados declarados, no los archivos originales ni una firma. Antes de cerrar o recargar, descarga los archivos transitorios.

Repite en una revisión nueva usando sus fuentes/registro nuevos, y comprueba tiempo activo de preparación, configuración, correcciones, verificación y revisión humana contra el flujo normal de la oficina. Consulta [PILOT_EVALUATION.md](../PILOT_EVALUATION.md) y [la prueba ciega interna](BLIND_OPERATOR_ACCEPTANCE.md). No extrapoles los controles sintéticos a ahorro humano, cobertura de formatos reales o pago.
