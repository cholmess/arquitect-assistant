# Seguimiento documental de portafolio y expediente

Las vistas de `DossierReporting.js` son derivaciones de solo lectura del estado de expediente que mantiene `dossierModel.js`. Se integran con `<PortfolioReporting dossiers={workspace.projects} asOf={fechaCivilOpcional} onSelectProject={seleccionarPorId}/>` y `<ProjectReporting dossier={dossier} asOf={fechaCivilOpcional}/>`; no persisten, mutan ni duplican el expediente.

## Contrato del cálculo

- Denominador: ítems requeridos activos, excluye archivados y N/A con declaración. Los condicionales sin `applicabilityDecision` permanecen en el denominador si son requeridos; se cuentan separadamente, incluso opcionales pendientes. No se infiere aplicabilidad de una carga de archivo.
- Indicadores separados: evidencia de revisión vigente (hash y revisión declarados), revisión documental vigente (responsable, nota y hashes actuales), presentación/entrega declarada (revisión y comprobante vinculados). Un estado incoherente con la revisión/hashes o con aplicabilidad condicional se presenta como revisión requerida, nunca como completado. No se releen archivos desde este informe ni se autentican personas.
- Avance documental: requeridos con revisión registrada vigente o presentación declarada vigente / requeridos activos. Sin requisitos el avance es indeterminado, no 0% ni 100%. Portafolio ponderado por requisitos activos en todos los proyectos activos, no promedio simple. Archivados visibles por filtro y en exportación, fuera de agregados.
- Bloqueos: requeridos faltantes, revisión requerida o condición de aplicabilidad pendiente; se muestra responsable declarado o sin asignar, fecha declarada y próxima acción documental genérica. No se prioriza seguridad/ingeniería ni se asignan personas por inferencia.
- Fechas civiles YYYY-MM-DD estrictas. Fecha de corte y horizonte elegidos explícitamente (7/14/30 días); fecha vencida estrictamente anterior al corte, hoy separado, horizonte inclusivo. Sin fecha no se inventa vencimiento. Fecha objetivo del proyecto es declarada, no prueba de un compromiso contractual.
- Plan vs estado: requeridos con fecha hasta corte/horizonte y evidencia/revisión/presentación vigente entre esos mismos requeridos. No se reconstruye un estado pasado ni se prueba puntualidad histórica: el corte compara fechas con el expediente cargado. Fecha de última actualización declarada y SHA-256 actuales constan en informe cuando existen.
- Tablero Kanban de estados derivados y calendario mensual/agenda; son vistas de lectura. El estado se cambia con transiciones del expediente, no arrastrando tarjetas en una vista.
- Informe HTML descargable con tabla de proyectos, fechas, bloqueos, aplicabilidad pendiente, evidencias y declaraciones vigentes, CSS de impresión, escape de todo contenido de usuario y sin JavaScript. En navegador se puede imprimir a PDF. No se adjuntan ni modifican planos/fuentes.

Este informe no representa avance de construcción, conformidad física, ingeniería, permiso ni aprobación profesional.
