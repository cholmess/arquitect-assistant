# Viñeta combinada: reevaluación de especímenes públicos existentes

**Resultado de falsación (2026-12-29, árbol `a63920d4e234cb5a45d5ce09ccfc56f30542d255`):** no se ha demostrado que la opción bloque + papel amplíe la compatibilidad con una plantilla real de oficina. La prueba sintética del producto demuestra el mecanismo; no demuestra cobertura de formatos, uso profesional ni ahorro humano.

## Denominador y control de procedencia

Se revisaron las **cuatro referencias anteriores** de DXF externo. Sólo **1/4** conservaba bytes originales locales con procedencia/licencia previamente documentada y huella independiente fijada, y se reejecutó esa fuente. Sin descargar de nuevo ni procesar originales privados; sin normalizar, reparar, exportar ni publicar fuentes o derivados.

| Referencia anterior | Estado de acceso y evidencia | Elegibilidad nueva |
|---|---|---|
| [JSCAD floorplan](https://github.com/jscad/sample-files/blob/master/dxf/dxf-parser/floorplan.dxf), MIT según README documentado anteriormente | Original local verificado: `6d761ecb1ab59664425eb1dcc6837a12611536c8e03e3f7855951a76786d159c`, 1 117 143 bytes. Reevaluado hoy. | **No**: auditoría estricta rechaza; papel solamente 3 VIEWPORT, ningún INSERT ni entidad directa admitida. |
| [Drawing Format Standard, EXA-CIV-SEC-001](https://github.com/African-River-Corridors/drawing-format-standard/blob/main/drawings/example/simple-section/out/EXA-CIV-SEC-001.dxf), Apache-2.0 documentada anteriormente | Espécimen completo sintético externo, SHA histórico `c9e2e22a73130b30cdab0b2e8b79176fdb2a566f5429f909554540eed2bc0861`; original local no localizado, no reejecutado. | Histórico: ningún INSERT de papel; subset **plano** manual de 29/344 entidades y 6 campos por handle; no demuestra modo combinado ni plantilla de oficina. |
| [CADCraft apartment.dxf](https://github.com/cetienne16/cad-craft/blob/main/examples/apartment.dxf) | Archivo local de 8 621 bytes, SHA medido `f7fc066e7941d71fe3b1a6a74d5d113e3e7fc1efab911e29511de1777ceaac60`, pero no se encontró el pin histórico ni licencia/commit exactos en las notas locales; «MIT/Apache» previo no basta para verificar procedencia inequívoca. Excluido de la relectura. | Histórico: ningún INSERT de papel; la referencia no se cuenta como prueba actual ni negativa verificada. |
| [Aalseth Residence, impervious_R12.dxf](https://github.com/OpeningDesign/Aalseth_Residence/blob/041509c70a5cffc9338f6679d094e98337862902/Models%20%26%20CAD%2FBIM%2FCAD%20-%20Linked%2Fimpervious_R12.dxf), CC BY-SA 4.0, atribución a todo el equipo | SHA histórico `7069fd7341982ec1c762024adb6443a87443fb45b6f1ba67ead4715ce025359f`; original local no localizado. Análisis anterior rechazó DXF binario R12; no se reconvirtió ni se reejecutó. | Histórico: fuera del lector DXF actual; el modo combinado no elimina esa restricción. |

**Resultados que sí pueden contarse:** 0/1 fuentes exactas reejecutadas elegibles en modo bloque, plano o combinado; incremento observado 0/1. 3/4 referencias no son reejecuciones verificadas hoy. **0 pares** reales de modelos y plantilla de una misma oficina con autorización, relación y revisión de impresión comprobadas. No extrapolar estos cocientes a un mercado: denominador demasiado pequeño y muestras no representativas.

## Relectura estricta del único original exacto

La llamada existente `office_titleblock_catalog` en worker aislado devolvió `DXF requiere reparación; no se modificará automáticamente.` El análisis original-only existente reprodujo **29 advertencias de metadata**, **24 referencias retenidas** y **3 656 entidades gráficas comprobadas**. Un inventario diagnóstico previo a la auditoría (sólo lectura, sin reconstrucción) observó AC1018, 967 entidades de modelo, 10 INSERT de modelo, un layout de papel con 3 VIEWPORT, 0 INSERT de papel, 0 ATTDEF en sus INSERT y 0 capas con tipos directos admitidos. El SHA del archivo original antes/después coincidió. Tiempo observado ~2,6 s en worker local y lectura diagnóstica; no es SLA ni medición de productividad.

Ningún campo, layout, tag, rol, región o exclusión fue inventado. El modo combinado exige **un INSERT de papel elegible y entidades directas de papel seleccionadas/excluidas explícitamente**, además de formato físico y áreas declarados; no se activa para objetos de modelspace, archivos que requieren reparación o láminas sin bloque. No se produjo preview candidato o ZIP.

## Siguiente validación comercial

Para demostrar compatibilidad adicional hace falta una plantilla neutral autorizada, en DXF de texto sin reparaciones, que realmente use bloque de viñeta con ATTDEF y marco directo de papel. Con el archivo exacto el operador debe declarar los roles, las áreas/escala y todos los handles seleccionados/excluidos. Primero probar catálogo y composición de una única hoja ficticia; luego comparar con un PDF trazado de la propia oficina y revisión CAD del responsable. No sustituir el archivo con una conversión DWG genérica ni prometer aprobación, equivalencia visual o ROI. Mantener la aceptación condicionada al inventario exacto, no al nombre de extensión.
