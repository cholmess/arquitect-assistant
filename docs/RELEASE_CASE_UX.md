# Flujo de entrega y navegación

Integrar `ReleaseCase.js` mediante ruta `/caso-entrega` y enlace visible «Flujo de entrega». No sustituye rutas existentes. Recorrido: evidencia/delta IFC opcional → cierre tabular → control externo → expediente → revisión humana. Otras selecciones abren sólo la tarea necesaria. Los archivos se descargan y vuelven a cargar explícitamente; las marcas de preparación son volátiles y declaradas, no aprobación ni validación. No se almacenan fuentes ni metadatos privados en el navegador. El QA de emisión interna requiere su propio ZIP, no el ledger externo.

El ejemplo del local comercial utiliza los archivos sintéticos estáticos de `/examples/retail-mep-pilot/`: ZIP y diez archivos individuales, instrucciones de configuración exacta. La llamada antigua a un modelo en un dibujo es deliberada: el título coincide pero el contenido requiere revisión. No es evidencia de producción/ahorro.

## Navegación responsive propuesta

Mantener nombres accesibles («Emisiones», «CAD», «Cuadros» etc.) y URLs originales, una instancia de cada enlace, sin ocultar los smoke links. Primer renglón corto: Arquitect Assistant, Proyecto, Flujo de entrega, Dossier. Segundo renglón de herramientas agrupado: **Evidencia y coordinación** (Cabidas, Coordinación, Emisiones, Inventario IFC), **Producción** (CAD, Cuadros, Reemisión, Producción IFC, Producción por contrato, Anclajes, Producción CAD, Reemisión anclada, Emisión completa), **Control** (Control de entrega, Cierre de cambios, Expediente, QA de proyecto). Usar nav semántico con etiquetas visibles, en móvil contenedor interno `display:flex; overflow-x:auto; min-width:0; white-space:nowrap`, escritorio filas responsivas. Mantener acceso por teclado y `aria-current="page"`; no crear menús ARIA ni enlaces duplicados. Los smoke de Playwright siguen encontrando los enlaces por nombre y pueden desplazar el contenedor. Simplificación futura: navegación por proyecto/fase basada en estado auténtico, no más botones independientes.

`cd frontend && CI=true npm test -- --watchAll=false --runInBand src/components/ReleaseCase.test.js`.
