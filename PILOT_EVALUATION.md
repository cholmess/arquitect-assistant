# Piloto de producción documental: protocolo de refutación

**Hipótesis:** una oficina que coordina fuentes CAD/BIM heterogéneas, recibe revisiones recurrentes y tiene decisiones técnicas ya aprobadas puede ahorrar trabajo de producción y reemisión sin perder fidelidad, trazabilidad ni control profesional. No es una plataforma que diseñe instalaciones, certifique planos o sustituya el juicio del proyectista.

## Comprador y alternativa

- Comprador hipotético: jefe de proyecto, coordinador de especialidades o dueño de consultora que cobra honorarios por entregable, y paga horas de dibujantes/modeladores o servicios externos.
- Usuario: profesional que transforma decisiones y cuadros de especialidad en láminas, prepara reemisiones y revisa paquete.
- No vender a quien ya resuelve el flujo de principio a fin dentro de Revit con herramientas existentes. [Chaos Glyph](https://www.chaos.com/glyph) ya automatiza vistas, láminas, etiquetas, cotas y tareas agrupadas; [Ideate](https://ideatesoftware.com/automating-document-issue-and-revision-records-using-ideate-software) gestiona revisiones mediante Revit/Excel. Preguntar primero cuántas tareas quedan fuera de esos flujos.
- [Encuesta Nacional BIM 2025, Universidad de Chile](https://fau.uchile.cl/dam/jcr%3A81c621db-2af1-42c2-8e62-bea7a423ebe9/informe_encuesta_bim_2025.pdf): uso regular de BIM distinto en arquitectura e ingeniería MEP (54% vs 39% de respondientes); 38% de usuarios usan IFC frecuente/siempre; 58% de arquitectos usuarios indirectos consultan BIM vía CAD. Esto sustenta investigar interoperabilidad, no demuestra que la solución sea necesaria.
- [Dirección de Arquitectura, MOP, requisitos técnicos V1](https://arquitectura.mop.gob.cl/documentaciontecnica/Documents/14132345DTDA-D05RequisitosTecnicos.pdf): especificaciones de entregables por especialidad, formatos, cotas, detalles y responsabilidades. El prototipo produce borradores documentales; no se compara contra una aprobación final.

## Evidencia independiente y contraejemplo competitivo

- En Chile, la [estrategia BIM de la DGOP/MOP](https://repositoriodirplan.mop.gob.cl/biblioteca/server/api/core/bitstreams/e95c3920-d467-41e2-ad1d-b2de69e079c7/content#page=9) describe el problema histórico de generar modelos BIM adicionales sobre planos 2D producidos por especialistas: beneficios limitados, más tiempo/coste e inconsistencias entre entregables. Es una razón para investigar el flujo de **fuentes realmente mixtas**, no para vender una capa BIM adicional que replique ese problema.
- El [manual de implementación BIM de PUCV](https://ict.pucv.cl/wp-content/uploads/2025/04/MANUAL-BIM-y-ANEXOS.pdf#page=88) incluye entre los productos de coordinación las vistas 2D, planos de especialidad y fichas de revisión. Las salidas parciales deben cotejarse contra el alcance real acordado y contra los archivos que las oficinas ya producen.
- El [estudio experimental de Rucki, Rębielak y Gołdasz (2025)](https://architectus.pwr.edu.pl/en/articles/impact-of-bim-environment-tool-modifications-on-reducing-time-for-developing-drawing-documentation/) reporta menores tiempos para tres ejemplares residenciales con BIM personalizado, aproximadamente 37–80%, mediante simulación/script del trabajo y comparación limitada con diseñadores experimentados. No mide el producto Edivetra. Indica que el rival fuerte puede ser **el entorno nativo de la propia oficina**: si sus plantillas y scripts ya producen los documentos y QA, no prometer ahorro.
- Para futura expansión, la [encuesta AIA ABI, marzo 2026](https://www.aia.org/resource-center/abi-march-2026-architecture-firm-billings-approach-growth) muestra que el 97% de los responsables encuestados sigue utilizando fases convencionales y el 66% registra horas de diseño por fase. Sugiere una métrica comprensible para medir coste, no disposición a comprar o tamaño de mercado chileno.

En el primer contacto autorizado, pedir un solo episodio concreto reciente y el método realmente usado; identificar qué porción fue edición literal, extracción de geometría ya decidida, compatibilidad, revisión o corrección manual. Si los archivos llegan ya sincronizados y los artefactos de revisión salen del incumbente, el episodio no es el objetivo inicial. Si Edivetra requiere añadir otra transcripción o duplicar un modelo, contabilizar esa carga como coste y permitir que el piloto falle. La decisión se apoya en el registro de trabajo observado y el pago, no en el número de líneas de código o de formatos.

## Reclutamiento (pendiente de permiso y contacto)

Tres tipos de oficina en Chile, sin contactar por ahora:

1. Arquitectura que recibe especialidades externas en DXF/DWG/PDF con revisión múltiple.
2. Consultora MEP que trabaja sobre arquitectura externa y tiene tareas repetitivas por recinto/equipo.
3. Equipo BIM consolidado con herramienta nativa como control de competitividad.

Cartas de intención o entrevistas no equivalen a pago. No utilizar ni transferir planos identificables de clientes sin autorización, condiciones de tratamiento y consentimiento de la oficina correspondiente. Preferir proyecto redactado de ejemplo suministrado por el profesional o fuente pública licenciada; no conservar en servicios remotos por defecto.

**Puerta de infraestructura del piloto nativo.** Preguntar antes de incorporar un episodio si TI dispone de una estación Linux x86_64 confiable y calificada para [el operador local](docs/PILOTO_TI_INICIO.md), con la capacidad y flujo de archivos autorizados requeridos. El perfil Docker de cartera/cierre no ejecuta el operador nativo; Docker Desktop, WSL, Windows y macOS no están calificados para éste. Una oficina con estaciones Windows puede conservar su flujo CAD/BIM habitual y, sólo si TI autoriza una estación compatible, transferir exportaciones IFC/DXF mediante su propio procedimiento de custodia. Si la estación o ese flujo no existen, registrar limitación de elegibilidad y episodio bloqueado; no exigir migración, abrir acceso remoto ni omitirlo del aprendizaje comercial. Medir el setup inicial, exportación, traslado y cotejo en las comparaciones; una segunda estación o soporte del proveedor también tienen coste.

## Diseño comparativo

- Mínimo 6 episodios reales retrospectivos (2 por tipo, dos profesionales independientes), con archivos de emisiones A/B y orden de cambio/decisión explícita. Separar preparación inicial (calibración, elección de capas y plantillas) de actualizaciones posteriores. Si no existen episodios reales, marcar prueba sintética y no afirmar ROI.
- Mismo objetivo de documentación en ambos brazos; archivos comparables y mismos criterios. Asignación cruzada de tareas equivalentes, alternando método para reducir efecto aprendizaje. El profesional puede usar su método habitual, incluidos scripts, Excel, Revit, AutoCAD y complementos; medir coste total, no comparar con una persona a la que se le prohíben herramientas.
- Prueba A: documentación repetitiva de ubicaciones/identidades ya decididas por persona competente. Prueba B: revisión de fuente que modifica ubicación, etiqueta o geometría; reemisión de láminas afectadas y conservación de las demás. Prueba C: tecnología heterogénea, fuente CAD y modelos/PDF de terceros; distinguir tareas realmente automatizadas de las manuales.
- Casos holdout además de los usados para desarrollo: room IDs ambiguos y renumerados, contornos abiertos, fuentes en unidades diferentes, geometría cambiante, revisión que no cambia contenido representado, omisión IFC, archivo requiere reparación, hojas retiradas, plantilla de oficina. El sistema debe abstenerse y explicar qué es manual.
- Revisor ajeno al método, paquetes anonimizados si es posible. Usa matriz de cambios esperados y revisa en herramientas CAD habituales, no en el mismo motor como único oráculo. Registrar discrepancias y criticidad. Ningún ensayo demuestra que sea seguro emitir sin revisión.

| Métrica | Cálculo |
|---|---|
| Horas activas netas por emisión | Preparación + traducción/configuración + producción + revisión + corrección + exportación |
| Tiempo de entrega | Inicio a paquete revisado; distinguir espera del motor de tiempo humano |
| Cobertura | Cambios correctos automatizados / cambios documentales elegibles; omisiones y abstenciones explícitas |
| Precision / recall documental | Cambios correctos / propuestos y cambios detectados / esperados; usar el registro de revisión real |
| Revisión humana | Minutos por lámina y número de correcciones por tipo; contabilizar también reparaciones y conversiones |
| Fidelidad | Entidades esperadas, ID, posición y unidades; hojas conservadas byte exactas; plot y plantilla revisados en CAD |
| Seguridad de documentos | Ningún archivo original sobrescrito; cambios no confirmados no emitidos; trazabilidad del origen y revisión |
| Frecuencia | Episodios por mes, número de láminas y frecuencia de revisión, medidos durante al menos cuatro semanas |

## Criterios para pasar (hipótesis, no resultados)

- Reducción mediana >=50% de horas activas netas en tareas elegibles y >=30% de tiempo extremo a extremo frente a **mejor flujo existente**. Registrar coste de la primera configuración; si sólo funciona en un caso ad hoc, no se considera repetible.
- Cero cambios documentales críticos no identificados en el conjunto revisado. El número pequeño no autoriza generalizar cero riesgo; toda discrepancia crítica detiene el piloto hasta análisis.
- >=80% de cambios elegibles cubiertos en los dos tipos de oficina heterogénea, con QA profesional menor que el tiempo manual ahorrado.
- Export aceptado para edición en el proceso real de oficina, no sólo DXF leído por la misma biblioteca. Si DWG/plantilla nativa son imprescindibles y no hay camino de integración fiel, el producto falla ese caso.
- Tras trabajar con el producto, al menos 3 de 10 oficinas calificadas aceptan pagar una factura/piloto; comprobar repetición después de cuatro semanas. Una encuesta de intención no pasa este gate.

## Economía unitaria: sensibilidad, no precio validado

Por oficina, define H = horas netas ahorradas al mes (incluye QA y configuración amortizada); C = costo horario cargado observado; V = H × C (sin contar errores evitados, porque deben validarse). Para 3× retorno bruto sobre software, techo experimental P <= V/3. Ejemplo hipotético, nunca usar como precio o salarios observados:

| H/mes | C hipotético CLP/h | V CLP/mes | P máximo para retorno 3× |
|---:|---:|---:|---:|
| 8 | 20.000 | 160.000 | 53.333 |
| 30 | 25.000 | 750.000 | 250.000 |
| 80 | 30.000 | 2.400.000 | 800.000 |

Un ticket enterprise de USD 3.000/mes exige un ahorro económico que supere USD 9.000/mes con este criterio. No afirmar que el gasto de construcción o el presupuesto de honorarios es TAM del software. Comparar además costo de compute, almacenamiento (si se autoriza), soporte/implantación y licencias CAD, y verificar margen bruto con episodios reales. Si la oficina compra principalmente una vez y no repite, reconsiderar suscripción.

## Preparar un piloto, no una demo comercial sin evidencia

1. **Autorizar alcance y datos.** El responsable de la oficina y, cuando corresponda, el titular de los diseños autorizan por escrito el episodio A/B, formatos, acceso, confidencialidad, uso sólo para evaluación, almacenamiento y eliminación. No usar datos de empleador o terceros por conveniencia; si no hay autorización, ejecutar únicamente el ejemplo sintético o fuentes públicas con licencia y atribución. No enviar a modelos externos por defecto.
2. **Instalar entorno controlado.** `LOCAL_PILOT.md` documenta loopback Compose verificado por CI real y límites. Para fuentes IFC grandes, `docs/LARGE_IFC_LOCAL.md` describe sólo operador dedicado y capacidad declarada; no aumentar límites del navegador ni proxy. Exportar copias a área de ensayo distinta de fuentes.
3. **Congelar verdad-terreno profesional.** Lista de cambio explícito, registro de láminas y referencias de contrato, archivos originales A/B hash, requisitos aplicables, criterio de aceptación y error crítico. Separar lo ineligible antes de comparar. No usar la propia salida del producto como único oráculo.
4. **Cronometrar mejor alternativa y producto.** Usar las plantillas de `examples/pilot-acceptance/` y el script `scripts/pilot_acceptance.py` para registrar setup, mapeo, QA, rework, issues, emisión, reporting, fuentes de espera y persona independiente. Medir primera y siguiente emisión con mismo estándar; la preparación que se repite cada vez cuenta como coste. Resultados sintéticos/ficción de tiempo se marcan como tales.
5. **Revisión profesional, no emisión automática.** Comprobar campos/evidencias vigentes, abstenciones PDF, geometría y normativa con herramientas/autoridad adecuadas; no cerrar cambios por mera coincidencia de título, checklist, OCR o autenticidad aparente de recibo. Registrar todas las excepciones y confirmar retorno/eliminación autorizados.
6. **Decisión comercial después del episodio.** Sólo si el ahorro neto y cobertura medidos superan el umbral acordado, discutir piloto pagado por separado; una demo no implica aceptación. Registrar pago/renovación real, tiempo de soporte y alternativa incumbente.

## Estado actual

- El flujo local sintético pasa pruebas adversariales de cuatro formatos nativos y fuentes A/B, exactitud de copias, recibos, cartera y dependencias. El testigo PDF deliberadamente deja casos visibles ambiguos en revisión; no es una prueba de ingeniería.
- Los modelos IFC independientes Aalseth y BIM4LCA licenciados ampliaron la prueba de interoperabilidad/escala. Son evidencia técnica (no un expediente real de cliente pagado ni verdad-terreno completa de cambios), no medición de tiempo de profesionales.
- El harness de piloto tiene fixtures, métricas de cobertura y errores críticos, registros de esfuerzo pareado. Una prueba ciega interna sintética independiente completó 88 interacciones lógicas y conservó el recibo exacto como recibido, sin revisar planos (ver docs/BLIND_OPERATOR_ACCEPTANCE.md). No hay todavía horas reales observadas, factura pagada, renovación ni aceptación de un proyecto de producción.
- La mayor hipótesis de uso es reducir las reconfiguraciones y re-cargas de artefactos entre herramientas y reutilizar perfiles en entregas repetidas, manteniendo trazabilidad y abstención. Antes de cobrar, probar la experiencia completa en episodios reales autorizados.

### Prospective operator capture (no observed customer results)

The [pilot operator kit](examples/pilot-acceptance/operator/README.md) adds an authorized local office onboarding checklist, frozen blind truth CSV, all-required-role denominator, exact automatic/final outcome capture, and separately timed office/seller support/customization. Its proposed thresholds are falsification criteria, not observed labor results or commercial validation. Existing machine and synthetic acceptance results are unchanged.

### Consecutive office cohort (no synthetic ROI)

The [local cohort companion](examples/pilot-acceptance/cohort/README.md) binds the exact existing four operator inputs to the prospectively enrolled sequence and records per-required-role D/E/M/P modality, office identity, declared authorization/comparable scope, reviewed artifact counts, and machine wall time separately. It withholds aggregate savings for synthetic, incomplete, noncomparable or failed-quality cohorts, including abandoned episodes. The initial office-wide 25% total active effort goal is a separate wedge test, not a replacement for the stronger eligible-task, coverage, repeat or paid validation criteria above. The companion authenticates neither office records nor human outcomes.
