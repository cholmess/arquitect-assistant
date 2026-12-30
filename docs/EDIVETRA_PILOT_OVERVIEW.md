# Edivetra — piloto de producción documental para oficinas de arquitectura y especialidades

*The AI production agent for architecture · Evaluación local en Chile*

**Para quién.** Jefatura de proyecto o coordinación MEP que trabaja con planos y registros de distintos consultores y debe incorporar decisiones ya tomadas, controlar revisiones y reconstruir expedientes. Si cada cambio exige editar varias fuentes, volver a cotejar láminas y demostrar qué se corrigió, esa preparación y revisión consume horas de entrega.

**Qué funciona hoy.**

- Conciliación de campos literales explícitamente mapeados en CSV, XLSX, DOCX y ciertos atributos DXF; copias derivadas verificadas contra los originales, discrepancias y obligaciones manuales visibles.
- Borradores DXF editables y PDF desde IFC autorizado de arquitectura y especialidades, o vistas y Tags literales de una fuente mixta seleccionados explícitamente. Viñeta compatible, corte, escala y alcance declarados.
- Borrador parcial de una selección explícita de ocurrencias IFC mediante operador local separado: no extrae la geometría del resto del modelo. Admite fuentes mayores dentro de límites independientes y registra omisiones/exclusiones; no equivale a la planta completa.
- Registro y comparación acotada de revisiones, control de identidad/campos literales PDF y expediente con recibos vinculados a archivos exactos. La evidencia se recibe como pendiente de revisión, no como aprobación.
- Experimental local: [contraste de asignación documental de recintos entre dos IFC](AUTHORED_ROOM_ASSIGNMENT_CHECK.md), mediante pares explícitos y relaciones directas; distingue discrepancia y abstención, no infiere ubicación física, geometría o diseño.

No pretende sustituir Revit y sus complementos cuando un modelo único ya resuelve la producción, ni competir sólo en marcado y comparación PDF como Bluebeam. La hipótesis es cerrar cambios documentales entre fuentes independientes con trazabilidad y abstenciones explícitas; falta validarla frente al mejor flujo existente.

**Primer episodio.** El responsable autoriza fuentes y un cambio ya decidido: ID de equipo, valor anterior/nuevo, unidad, roles obligatorios y láminas afectadas. Se diagnostican formatos, se declaran mapeos y se revisa el plan; sólo entonces se confirman copias compatibles. Se cotejan los PDF/DXF y registro vigentes. El profesional comprueba contenido, corrige excepciones y revisa/exporta el expediente. No se alteran originales ni se emite automáticamente.

**Límites.** Piloto local Linux x86_64, equipo confiable y portal ordinario opt-in (32 MiB agregados; IFC ordinario ≤16 MiB/fuente). El [operador de selección parcial](LARGE_SELECTED_IFC_GEOMETRY_PREPARATION.md), con CLI o [portal local dedicado](LOCAL_LARGE_SELECTED_IFC_PORTAL.md), tiene límites separados (≤96 MiB/fuente, selección explícita, recursos locales y revisión; portal dedicado exige ≥8 GiB RAM total y ≥6 GiB disponible), no se habilita por defecto ni equivale a producir la planta completa. Fórmulas, dependencias, campos ambiguos, plantillas o PDF no verificables pueden bloquear. DWG nativo no soportado; exportación autorizada y trazado profesional. No diseña instalaciones, verifica normativas, garantiza cobertura ni aprueba/firma planos.

**Evidencia actual (sintética, no comercial).**

- **Tres cambios consecutivos** A→B, B→C y C→D del mismo proyecto ficticio Patio Norte: cada ciclo conserva ocho originales, actualiza tres copias nativas de registros y produce dos pares DXF/PDF desde el IFC entregado por el autor. Se verificaron los campos, controles ajenos al cambio y los bytes de archivos/recibos en cada repetición; un identificador local distinto en D requiere un vínculo explícito, no equivalencia automática. [Recorrido ficticio A→B→C](PATIO_CLOSED_LOOP_CHALLENGE.md) y [evidencia de la tercera repetición](../PRODUCT_DIRECTION.md).
- **Cuatro especialidades** en fuentes ficticias independientes (arquitectura, electricidad, sanitario y HVAC): el control de metadatos de rótulo v2 se abstuvo en cuatro láminas debido a la evidencia PDF. El modo v3 experimental y explícito, con selector literal de bloque por lámina y prueba acotada de contorno inicial, verificó los ocho campos PDF y ocho CAD; no verifica el contenido técnico ni declara una emisión lista. [Políticas y límites](PDF_IDENTITY_GATE_POLICY.md).
- **Repetición y excepciones:** LUMEN: dos actualizaciones, una coincidencia y dos vínculos de metadatos; contenido pendiente. Aurora: dos pares DXF/PDF verificados; mixto: dos vistas con Tags seleccionados. Repetir papelería en un segundo proyecto redujo 16 operaciones iniciales a 4 esenciales, restaurando 13 campos; Brisa bloqueó el plan, sin producir láminas.

Estas son observaciones de ejecuciones sintéticas internas, incluidas abstenciones; no son horas humanas ahorradas, compatibilidad de oficina ni ROI.

**Evidencia técnica real, no comercial.** En modelos IFC licenciados y diferentes emisiones del mismo proyecto se verificaron dos pares nativos source-only (arquitectura y ventilación); calefacción se bloqueó en el motor ordinario. El nuevo flujo parcial recuperó exactamente los cuatro elementos declarados y generó dos pares DXF/PDF, 112 y 152 líneas verificadas, en 12,5 y 14,1 s de plan/ejecución/reverificación; el segundo IFC tenía 20,89 MB. No son horas humanas ni prueba de coordinación, de oficina, cobertura completa o aceptación. [Witness y límites](REAL_NATIVE_DIGITALHUB_HOLDOUT.md).

**Criterio para continuar.** Cuatro episodios reales consecutivos, autorizados, en dos oficinas. Congelar obligaciones y clasificar D (nativo admitido), E (exportación literal autorizada), M (manual/no verificable), P (permiso/original pendiente). Medir preparación, revisión y retrabajo completos, incluidos no soportados, frente al mejor método habitual. Meta inicial: ≥25% menos esfuerzo activo total, cero falsos verdes y voluntad de pago demostrada mediante un piloto o continuación efectivamente pagados. No hay validación pagada todavía. Usa el [registro prospectivo de episodios](../examples/pilot-acceptance/cohort/README.md) para conservar también fallos, abandonos y calidad incompleta.

[Inicio del coordinador](OPERATOR_START.md) · [Primer cambio](PILOTO_OFICINA_PRIMER_CAMBIO.md) · [Prácticas ordinaria](ORDINARY_NATIVE_TRAINING.md) y [mixta](MIXED_NATIVE_TRAINING.md) · [Compatibilidad](PILOT_SOURCE_COMPATIBILITY.md) · [Protocolo de evaluación](../PILOT_EVALUATION.md).
