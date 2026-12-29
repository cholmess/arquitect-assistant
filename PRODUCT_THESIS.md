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

## Producto verificable hoy vs brechas

**Candidato de piloto local, no producto comercial validado.** El repositorio permite probar un flujo integrado con archivos sintéticos, registros reales licenciados de lectura y verificaciones adversariales. La evidencia se conserva como documentos y hashes declarados, no firma profesional.

- **Cartera y entrega:** crear, archivar/restaurar/eliminar proyectos; checklist contractual y perfiles acotados; registro CDE importable pendiente, recibos explícitos por SHA, estados distintos recibido/revisado/presentado, dashboard, Kanban/calendario/reportes. Hitos contractuales y dependencias en workspace v2 local versionado, con respaldo explícito, conflicto entre pestañas y recálculo maestro; las decisiones históricas no equivalen a preparación vigente ni aceptación autenticada. Workspace local por defecto; copia remota de metadata v1 opt-in no equivale a colaboración/SSO ni almacenamiento de fuentes.
- **Motor documental:** fuente IFC y diferencias explícitas, borrador no aprobado; contrato y copias nativas CSV/XLSX/DOCX y atributos DXF precisos. Reverificación de ambos IFC, recibos, valores y fuente/copia DXF. Reemisión nativa selectiva con misma plantilla y fuentes exactas; conserva pares no afectados byte a byte. Control de metadatos PDF/DXF y lectura de campo PDF explícito bajo guards conservadores. Texto oculto/custom, superposiciones, geometría no compatible y evidencia insuficiente quedan manuales; el demo retail original NO demuestra todos los campos PDF porque su línea cruza los campos. No equivalencia técnica/geométrica CAD/PDF.
- **Pruebas externas:** tres revisiones licenciadas reales de Aalseth revelaron una falla de conversiones de longitud; se corrige y verifica contra lector independiente. Perfil ampliado muestra más elementos y cambios explícitos sin modificar hashes del default. Candidatos exactos cross-GUID no son identidad certificada. Ejemplos BIM4LCA de 82–84 MB procesados individualmente y como par por servicio dedicado de metadata, separado/opt-in; límite habitual de 16 MiB no se relajó. Son datasets/ejemplos, no ahorro medido de un cliente.
- **Piloto reproducible:** `LOCAL_PILOT.md` describe dos contenedores sólo loopback, CI real del perfil corregido construyó imágenes y probó proxy/cierre sintético sin despliegue. `examples/pilot-acceptance/` separa calidad detectada, elegibilidad, errores críticos, tiempo humano efectivo contra el mejor baseline, costes y reuso. No confundir ejecución de un caso sintético con facturación.

**Brechas que deciden el negocio:**

1. Configuración repetida: un perfil de mapeo reutilizable con precondiciones verificadas debe amortizarse en siguientes emisiones; si cada archivo exige intervención artesanal, el ahorro y el margen desaparecen.
2. Cobertura honesta: PDFs CAD con fonts/capas/visibilidad complejas, inputs no soportados y mapeos semánticos ambiguos requieren revisión. Medir cuántos documentos elegibles se cierran sin corrección, no sólo cuántos se leen.
3. Persistencia y operación: v2 durable local ya tiene migración y pruebas de conflicto/respaldo. Quedan operación remota v2 (desactivada por defecto, no presumir disponibilidad), identidades/roles individuales, cuotas y control de recursos de oficina; no activar sin pruebas de paridad y seguridad. No asumir que prototipo de metadata cubre producción geométrica IFC grande.
4. **Trabajo real pagado y repetido:** no existe hoy un piloto pagado ni medición de horas profesionales. Comparar contra stack existente del comprador incluyendo configuración, correcciones, reemisión y revisión. Si un competidor resuelve el trabajo completo igual o mejor, recortar o pivotar.

## Gates

Aplicar PILOT_EVALUATION.md con tres pilotos pagados de diez compradores calificados, tareas comparables reales, mejor baseline existente, ≥50% reducción mediana de tiempo humano neto, ≥80% de cambios elegibles cubiertos, cero errores documentales críticos silenciosos observados, al menos dos pagos repetidos durante cuatro semanas, preparación amortizable y margen de software razonable. No más feature breadth si esto falla. Medir por expediente y por revisión; un dashboard debe ayudar a detectar trabajo no terminado, no esconderlo.
