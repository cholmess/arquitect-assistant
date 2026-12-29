# Tesis de producto — hipótesis a refutar, 29 diciembre 2026

## Producto al que apuntar

**Sistema de producción y control del expediente técnico, no un editor de planos genérico.** El equipo declara el alcance de entrega (checklist base adaptable al mandante), ve documentos/evidencias que faltan o están obsoletos, y propaga decisiones técnicas explícitamente aprobadas entre los artefactos de trabajo. Cada estado debe indicar qué fue verificado documentalmente, qué es declarado por el usuario y qué requiere juicio/firma profesional.

Dos capas se refuerzan:

1. **Expediente:** checklist configurable, identificadores, requisitos, dependencias, responsables, revisión, estado, evidencia y trazabilidad de cada entrega. Los documentos pueden ser PDF, DXF/DWG, IFC, XLSX, EETT DOCX, BOQ y otros respaldos aportados. Ver progreso por especialidad/fase; los opcionales y excluidos deben distinguirse de los obligatorios. Nunca convertir una lista completa en una aprobación técnica. Un checklist genérico es útil pero no diferenciador por sí solo.
2. **Motor de evidencia y cambios:** extrae dependencias explícitas de los insumos, reconcilia fuentes independientes, propone cambios sólo bajo contrato/aprobación explícita, verifica copias nativas en el alcance soportado y señala lo no verificable. El profesional trabaja en sus herramientas existentes y retiene control de la emisión. No inferir tamaños/cantidades de ingeniería.

## Lo que cambió al cuestionar la idea

El competidor [Nomic](https://www.nomic.ai/ai-drafting/autocad) ya ofrece edición nativa CAD, redlines, título/estilo y reemisión según información del proveedor. [SWAPP](https://swapp.ai/products/documentation/) automatiza documentación BIM; [Chaos Glyph](https://www.chaos.com/glyph) e [Ideate](https://ideatesoftware.com/ideate-bundles-purchase) cubren tareas repetitivas de Revit, incluso revisiones. [Presto Chile](https://prestochile.cl/presupuesto-bim-revit/) vincula cantidades BIM y presupuesto; [Revizto](https://revizto.com/product/api) coordina issues y propiedades. No asumir que estas herramientas no pueden cerrar cambios entre fuentes; compararlas en piloto.

Por eso no competir sólo en generar DXF, enumerar láminas, rediseñar la disciplina o hacer consultas con IA. Investigar un dolor residual: **el cierre de cambios/un expediente cuando las distintas especialidades, CAD/BIM, hijos de modelos, presupuestos y EETT son producidos y revisados separadamente**, especialmente cuando el propietario repite su estándar en muchos locales/edificios.

## Compradores y evidencia

1. Consultoras de especialidades MEP con honorarios por entrega y revisiones, no simplemente un arquitecto individual.
2. Equipos centrales de retail/portfolio de proyectos repetidos, con estándar de equipos y múltiples consultores externos.
3. Coordinadores/consultoras que cobran revisión y control de expedientes; posible canal, no reemplazarlos sin evidencia.

Fuentes primarias/contrastadas:
- [CAPREDENA 721-9-LQ25](https://www.mercadopublico.cl/Procurement/Modules/RFB/DetailsAcquisition.aspx?qs=tlmhFlRmIrdQGhq5cqMcGQ%3D%3D), contratos recurrentes de asesoría/inspección; [detalle de adjudicación](https://www.todolicitaciones.cl/licitacion/721-9-LQ25) CLP22.480/h asesoría de proyectos (tarifa externa, no costo de empleado ni WTP SaaS).
- [Lo Barnechea, contrato 2024](https://lobarnechea.cl/transparencia/DEC_DCGC_321208_0063__29-04-2024__.pdf#page=6), CLP4,46m por especialidad sanitaria/aguas lluvias con varios entregables y correcciones; no es presupuesto de software.
- [Universidad de Chile, licitación 5510-3-LS26](https://www.mercadopublico.cl/Procurement/Modules/RFB/DetailsAcquisition.aspx?qs=3Uf6L2rHJ8uQ72AKuxyg8g%3D%3D), marco de 24 meses con coordinación de especialidades bajo demanda.
- [Cencosud, memoria 2025](https://www.cencosud.com/cencosud/site/docs/20260410/20260410085306/memoria_integrada_2025_cencosud.pdf#page=12), 20 aperturas y 97 remodelaciones entre mercados; frecuencia potencial, no prueba de nuestro problema ni gasto atribuible.
- [Encuesta Nacional BIM U. Chile 2025](https://fau.uchile.cl/dam/jcr%3A81c621db-2af1-42c2-8e62-bea7a423ebe9/informe_encuesta_bim_2025.pdf), heterogeneidad arquitectura/MEP y formatos.
- [SII actividad económica](https://www.sii.cl/sobre_el_sii/empresas/PUB_ACT.xlsb), [trabajadores](https://www.sii.cl/sobre_el_sii/empresas/PUB_ACT_TRTRAB.xlsb): 3.302 empresas arquitectura, 14.661 ingeniería empresarial, 5.525 servicios profesionales de ingeniería en categorías 711001–3 del año 2025; 1.829 de estas declaran >=10 trabajadores dependientes. Incluye no edificación, minería/industria; **no es TAM cualificado**. Chile puede ser laboratorio comercial, no tesis venture por sí mismo.

## Economía: umbral, no precio inventado

Si H son horas activas netas ahorradas al mes después de configuración/QA y C el costo horario cargado medido, ahorro bruto V=H×C. Un precio de software P justifica retorno bruto 3× si H≥3P/C. Usando sólo como sensibilidad la tarifa externa CLP22.480/h:

| Precio hipotético mensual | Horas netas/mes requeridas para 3× |
|---:|---:|
| CLP150.000 | 20,0 h |
| CLP500.000 | 66,7 h |
| CLP1.000.000 | 133,5 h |

No existe evidencia de que el comprador ahorre ese tiempo, pague esos montos ni renueve. Si las oficinas del piloto son pequeñas, requieren demasiada configuración o la preparación es ocasional, un SaaS enterprise puede no funcionar. El camino a escala internacional debería partir de repetición por portfolio y plantillas reutilizables, no de multiplicar licencias aisladas de bajo valor.

## Producto verificable hoy vs gaps

- Flujo sintético de liberación: una decisión aprobada de equipo/ID, tres registros independientes Office/CSV, vínculos a láminas esperadas, control metadata y expediente explícito de revisión humana pendiente; exactitud de copias bajo límites conservadores. No indica diseño correcto ni que plano contenga el cambio si sólo coincide título.
- Datos IFC y CAD explícitos: fuente y SHA, identidad y propiedades/atributos existentes, sin recintos, conexiones ni medidas inferidas. Fuente nativa frágil se abstiene o analiza sólo lectura de manera explícita.
- Pendiente: conectar el cambio de fuente con una actualización CAD específica cuando exista ID/atributo explícito y precondición exacta; reimpresión PDF y verificación independiente. Evidencia de geometría/diseño sigue requiriendo profesional. Dashboard de expediente con checklist adaptable y evidencia por requisito, no aprobación normativa.
- Falta decisiva: **trabajo real pagado**. Prueba sintética o lectura de modelo CC BY no sustituye un episodio profesional. Un competidor que resuelve bien el flujo completo es motivo de pivotar.

## Gates

Aplicar PILOT_EVALUATION.md con tres pilotos pagados de diez compradores calificados, tareas comparables reales, mejor baseline existente, ≥50% reducción mediana de tiempo humano neto, ≥80% de cambios elegibles cubiertos, cero errores documentales críticos silenciosos observados, al menos dos pagos repetidos durante cuatro semanas, preparación amortizable y margen de software razonable. No más feature breadth si esto falla. Medir por expediente y por revisión; un dashboard debe ayudar a detectar trabajo no terminado, no esconderlo.
