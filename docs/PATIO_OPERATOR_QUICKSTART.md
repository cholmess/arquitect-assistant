# Patio Norte A→B→C · recorrido de operador

Dos revisiones documentales sin archivos de clientes. **FICTICIO NO CONSTRUIR**:
el IFC ya contiene la geometría del autor; Edivetra no diseña ni mueve equipos.
No acredita aprobación, emisión, cumplimiento ni ahorro humano.

## 1. Prepara el equipo y los originales

TI sigue el [checklist de inicio local](PILOTO_TI_INICIO.md): prepara el piloto Docker (modo 1) y el entorno Linux del operador ordinario (modo 2); el operador parcial dedicado no es necesario. Usa el [generador de insumos](PATIO_CLOSED_LOOP_CHALLENGE.md);
entrega primero `AB` y después `BC`. Lee `encargo.md` y `decision.txt`: no
contienen planes confirmados. Guarda descargas separadas de los originales.

La [exhibición estática](PATIO_CLOSED_LOOP_STATIC_EXHIBIT.md) muestra resultados
precomputados de otra instancia, no entradas para este ejercicio.

## 2. Proyecto y cierre literal (revisión B)

En **Proyectos** (`/proyectos`), crea Patio Norte con **Cambio documental
acotado**. Define el requisito documental y revisión esperada B, responsable
y aplicabilidad que correspondan al encargo ficticio. En **Flujo de entrega**
(`/caso-entrega`) elige **Solo cambios literales** y abre **Cierre de cambios**
(`/cierre-cambios`).

- Declara el cambio, ID canónico, valor anterior/nuevo, unidad y responsable
  según la decisión; elige los tres roles. Carga el CSV de cotización, el
  XLSX de equipos y el DOCX de especificación. Lee los encabezados y
  selecciona las referencias locales explícitas y el campo indicado; no
  sustituyas todos los textos coincidentes.
- Pulsa **Verificar dependencias**. Contrasta las propuestas y los controles
  que deben permanecer intactos. Si la fuente es ambigua o no verificable,
  registra el bloqueo. Confirma la copia exacta sólo después de revisar.
  Descarga el ZIP de cierre; si usas sesión, **Descargar y conservar ZIP
  exacto en esta sesión**. Extrae y conserva su `closure-evidence.json`.

## 3. Láminas nativas A y B

Abre expresamente el [portal local confiable](LOCAL_DOCUMENTARY_WORK_ORDER_PORTAL.md)
y elige **Preparar vistas IFC mixtas · asistente de decisiones explícitas**.
No compartas el enlace/token ni expongas el puerto.

Para A y luego B, selecciona el IFC correspondiente y `papeleria.dxf` de AB.
Consulta el catálogo de Tags y el inventario de papel observado. Según el
encargo, declara A3/1:50, nivel, ocurrencias de muros y marcadores, sus modos,
planos/bandas, contexto arquitectónico y propósito; excluye muebles.
Declara las láminas/revisiones (A-101 mantiene A; E-101 según el modelo) y
elige los Tags existentes de E-101 con su posición/altura explícitas.
Revisa los campos, entidades y regiones de viñeta y viewport; no copies
confirmaciones de otros modelos.

Revisa y pulsa **Componer candidata exacta confirmada**. Después,
**Seleccionar candidata y fuentes para el plan de vistas**. Prepara y revisa
el plan de sólo lectura (alcance, omisiones, colocación y campos); confirma
por separado **Generar borradores de vistas confirmados**. Descarga el ZIP
y recibo nativos exactos. Comprueba Tag y posición en el cuerpo real DXF/PDF,
no sólo el título. No reetiquetes A como B.

**Antes de cambiar de fuente, conserva por cada estado los seis archivos:**

1. IFC original; 2. DXF de papelería original; 3. **inventario fuente JSON
exacto**; 4. **declaración de vistas JSON exacta**; 5. **receta de vistas JSON
exacta**; 6. **plan de vistas JSON exacto**. Retén también ZIP y recibo nativo
aparte, sin renombrar ni reserializar entradas vinculadas al plan. Descarga
un **perfil de papelería sin confirmar** para repetir.

## 4. Comparar, recibir y repetir C

En el portal, abre **Comparar revisiones de dos planes mixtos exactos
(sólo lectura)**. Selecciona los seis archivos A y los seis B (12 en total,
32 MiB agregados). Declara explícitamente los pares de vista y el marco común
sin transformación; **Comparar los dos planes exactos**. Descarga el registro
JSON. Revisa diferencias/abstenciones: no equivale a detectar todo cambio,
certificar alineación ni conservar automáticamente láminas anteriores.

Vuelve al requisito B del proyecto. Con **Inspeccionar recibo JSON** selecciona
e inspecciona cada recibo de cierre y nativo pertinente; comprueba el SHA y
alcance, declara el destino cuando se solicite y elige **Adjuntar como
recibido**. El registro de comparación, si no se reconoce como recibo tipado,
se conserva mediante **Adjuntar evidencia**. No registres revisión/presentación
sin una decisión humana distinta.

Para C, abre BC y cambia explícitamente la revisión esperada del requisito,
sin sustituir evidencias históricas. Repite el cierre con sus nuevos originales
y decisión. Usa B archivado (IFC idéntico al anterior de BC), no lo regeneres.
Lee el nuevo inventario; con papelería exacta, revisa **Reutilizar papelería
exacta** y **Aplicar papelería sin confirmar**. No hereda IFC, Tag, alcance,
escala, revisión, valores ni permisos. Declara y confirma de nuevo composición
y plan C. Conserva sus seis entradas, ZIP/recibo, compara B→C y recibe los
nuevos recibos en C.

**Opcional avanzado:** el [paquete separado por origen histórico/actual](MIXED_NATIVE_HISTORICAL_CURRENT_REVIEW.md)
requiere decisiones explícitas y los dos ZIP/recibos; no es emisión vigente.
El [testigo literal entre recibos](CROSS_ARTIFACT_DECLARED_LINK_WITNESS.md)
contrasta declaraciones fijadas por hash, no relee originales ni aprueba.
Al terminar cierra el operador local; conserva las descargas y los pendientes.
Para un piloto real, mide con el [protocolo de evaluación](../PILOT_EVALUATION.md).
