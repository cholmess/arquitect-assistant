# Reverificación operativa IFC → contrato → copias emitidas

Panel independiente `IfcClosureVerification` y endpoint `POST /api/v1/ifc-closure-verification/verify` (router `app.api.ifc_closure_verification.router`), sin persistencia de proyecto.

## Uso

1. Vuelve a aportar los IFC anterior y actual originales (hasta 16 MB cada uno), el JSON de borrador guardado desde «Mapear al cierre» (hasta 2 MB) y el ZIP real emitido por Cierre de cambios (hasta 16 MB).
2. Si conservaste los SHA del borrador y del contrato aprobado por separado, decláralos para comparar; no se sustituyen por un SHA recalculado. No se autentica a quien aporta el SHA.
3. El motor IFC aislado verifica bytes y reconstruye registro/delta y borrador exactos a partir del mapeo explícito. Se compara el sobre completo, incluyendo GUID, clase, STEP, tipo, valores, representación decimal, semántica y roles. Si los nombres físicos de carga difieren, se exige igualdad de bytes y se registra la diferencia de nombres; la reproducción utiliza los nombres declarados originales porque participan en el hash. Los borradores antiguos que no se reproducen exactamente deben regenerarse y revisarse; no se reconstruyen datos omisos.
4. La acción aislada existente `release_ledger_template` ejecuta `closure_contents`, que verifica recibo, confirmación y copias reales CSV/XLSX/DOCX, releyendo las celdas y sus unidades. Se compara el SHA del recibo producido por esa verificación con el recibo leído desde **el mismo ZIP inmutable**. No se ejecuta un parser nativo Office en el proceso web.
5. Se contrasta cada cambio mapeado del borrador reproducido con el contrato declarado dentro del recibo. Se separan cambios exactos, valores/unidades/roles modificados, mapeos ausentes y cambios aprobados sin vínculo IFC. La prueba de celda de una fila modificada corresponde al contrato real emitido, no al hecho IFC exacto. No se enlaza por parecido.
6. Descarga un paquete JSON limitado a 4 MB que conserva hashes de IFC, registro, comparación, borrador reproducido, filas mapeadas, contrato, recibo y ZIP; pruebas de celda exacta, rol, archivo, SHA de copia, valor/unidad verificados y estado previo **declarado**. El paquete tiene un SHA de contenido propio. Requiere aún decisiones humanas sobre significado, equivalencia de ID/campo, alcance, planos y aprobación profesional.

No se leen los documentos de Office originales anteriores ni láminas PDF/DXF. No se verifica desempeño de ingeniería ni normativa, autoría, certificación, firma o permiso. Las declaraciones de mapeo/profesional del recibo son autodeclaradas. Los hechos no seleccionados, cambios geométricos, relaciones, identidad ambigua, valores ausentes o unidades no resueltas no quedan cubiertos. No se modifican fuentes; las cargas se cierran al finalizar.

## Reproducción

`pytest -q tests/test_ifc_closure_verification.py` prueba datos IFC sintéticos y copias CSV/XLSX/DOCX generadas independientemente, alteración de bytes/STEP, SHA fijados, salida adulterada aun con recibo rehashado, diferencias y cambios sin vínculo, y API independiente. El test de UI verifica carga completa, SHA requerido si aportado, visualización de discrepancia y estado obsoleto. `scripts/smoke_ifc_closure_verification.py` monta el componente real en un CRA temporal y la API real, sin cambios al router/App de producción; Chromium verifica descarga JSON y rechazo de fuente cambiada.
