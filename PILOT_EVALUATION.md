# Piloto de producción documental: protocolo de refutación

**Hipótesis:** una oficina que coordina fuentes CAD/BIM heterogéneas, recibe revisiones recurrentes y tiene decisiones técnicas ya aprobadas puede ahorrar trabajo de producción y reemisión sin perder fidelidad, trazabilidad ni control profesional. No es una plataforma que diseñe instalaciones, certifique planos o sustituya el juicio del proyectista.

## Comprador y alternativa

- Comprador hipotético: jefe de proyecto, coordinador de especialidades o dueño de consultora que cobra honorarios por entregable, y paga horas de dibujantes/modeladores o servicios externos.
- Usuario: profesional que transforma decisiones y cuadros de especialidad en láminas, prepara reemisiones y revisa paquete.
- No vender a quien ya resuelve el flujo de principio a fin dentro de Revit con herramientas existentes. [Chaos Glyph](https://www.chaos.com/glyph) ya automatiza vistas, láminas, etiquetas, cotas y tareas agrupadas; [Ideate](https://ideatesoftware.com/automating-document-issue-and-revision-records-using-ideate-software) gestiona revisiones mediante Revit/Excel. Preguntar primero cuántas tareas quedan fuera de esos flujos.
- [Encuesta Nacional BIM 2025, Universidad de Chile](https://fau.uchile.cl/dam/jcr%3A81c621db-2af1-42c2-8e62-bea7a423ebe9/informe_encuesta_bim_2025.pdf): uso regular de BIM distinto en arquitectura e ingeniería MEP (54% vs 39% de respondientes); 38% de usuarios usan IFC frecuente/siempre; 58% de arquitectos usuarios indirectos consultan BIM vía CAD. Esto sustenta investigar interoperabilidad, no demuestra que la solución sea necesaria.
- [Dirección de Arquitectura, MOP, requisitos técnicos V1](https://arquitectura.mop.gob.cl/documentaciontecnica/Documents/14132345DTDA-D05RequisitosTecnicos.pdf): especificaciones de entregables por especialidad, formatos, cotas, detalles y responsabilidades. El prototipo produce borradores documentales; no se compara contra una aprobación final.

## Reclutamiento (pendiente de permiso y contacto)

Tres tipos de oficina en Chile, sin contactar por ahora:

1. Arquitectura que recibe especialidades externas en DXF/DWG/PDF con revisión múltiple.
2. Consultora MEP que trabaja sobre arquitectura externa y tiene tareas repetitivas por recinto/equipo.
3. Equipo BIM consolidado con herramienta nativa como control de competitividad.

Cartas de intención o entrevistas no equivalen a pago. No utilizar ni transferir planos identificables de clientes sin autorización, condiciones de tratamiento y consentimiento de la oficina correspondiente. Preferir proyecto redactado de ejemplo suministrado por el profesional o fuente pública licenciada; no conservar en servicios remotos por defecto.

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

## Estado actual

- Fixtures sintéticos y modelo de clínica público redactado demuestran factibilidad local de extracción, colocaciones explícitas y reemisión selectiva. No miden ahorro humano ni sustituyen QA experto.
- No se dispone de archivos de emisión reales A/B de oficina, tiempos observados, pago, ni aceptación de salidas para un flujo de producción.
- Holdout DXF externo mostró rechazo de metadatos reparables: la robustez de entrada y fidelidad nativa son trabajos prioritarios antes de un piloto serio.

### Prospective operator capture (no observed customer results)

The [pilot operator kit](examples/pilot-acceptance/operator/README.md) adds an authorized local office onboarding checklist, frozen blind truth CSV, all-required-role denominator, exact automatic/final outcome capture, and separately timed office/seller support/customization. Its proposed thresholds are falsification criteria, not observed labor results or commercial validation. Existing machine and synthetic acceptance results are unchanged.
