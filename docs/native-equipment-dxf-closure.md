# Cierre de cambios de equipo en atributos DXF nativos

El mismo contrato de cambios de especialidades puede ahora cubrir un archivo DXF además de XLSX, CSV y DOCX. El rol opcional `native_dxf` debe declararse explícitamente en cada cambio afectado. Los valores anteriores/nuevos, unidades, responsable y referencia de aprobación se declaran, no se infieren. La identidad del aprobador permanece no autenticada. Un bloqueo en cualquier rol impide emitir copias parciales.

## Flujo reproducible

En Cierre de cambios, seleccionar el rol «Atributos de equipo DXF». Cargar DXF de texto UTF-8 R2007–R2018 (hasta 1 MB), indicar layout exacto (p. ej. `Model`), nombre del bloque, tag de identidad estable y tags de valor/unidad de cada campo. Unidad fija también admitida como declaración explícita, no como comprobación de contenido. El ID estable nunca se cambia; para modificar un código visible de equipo se mapea ese código como campo de valor separado de la identidad inmutable.

«Cargar ejemplo Office + DXF nativo» carga los tres activos sintéticos Office existentes y un DXF nuevo con dos bloques DEMO_EQUIPMENT, FX-01 y FX-02. El contrato requiere modelo MX-A → MX-B únicamente para FX-01. Confirmar de nuevo aprobación, verificar dependencias y confirmar revisión exacta. El ZIP incluye las copias CSV/XLSX/DOCX/DXF, el recibo y una copia intacta de la fuente DXF en `sources/demo-equipos.dxf`. FX-02 y todos los demás bytes deben quedar intactos. Esto es un ejemplo sintético, no evidencia de producción ni trabajo real de una oficina.

Ejemplo de extensión al contrato (mantener aprobaciones y demás roles):

```json
{
  "id": "FX-01",
  "field": "modelo",
  "old": "MX-A",
  "new": "MX-B",
  "unit": "texto",
  "required_roles": ["schedule", "boq", "spec_register", "native_dxf"]
}
```

Mapeo por archivo en el mismo multipart de `POST /api/v1/release-closure/preview` y `/export`:

```json
{
  "demo-equipos.dxf": {
    "role": "native_dxf",
    "layout": "Model",
    "block": "DEMO_EQUIPMENT",
    "id_tag": "ID",
    "aliases": {},
    "fields": {
      "modelo": {"attribute_tag": "MODEL", "unit_tag": "UNIT"}
    }
  }
}
```

El rol DXF requiere archivo DXF y viceversa, un único archivo y layout por rol. Alias sigue esquema exacto canónico→local. No mapea identidad, valor y unidad a tags coincidentes. Múltiples campos de valor distintos pueden pertenecer al mismo equipo. Si una misma identidad aparece en otro layout, se informa alcance ajeno y se conserva sin editar; no se afirma cierre de ese layout. Los contratos/tablas anteriores siguen las mismas rutas, roles y status `verified_declared_tabular_closure`; los recibos mixtos usan `verified_declared_mixed_closure`, campo adicional `native_dxf_sources` y entrada ZIP de fuente exacta. Límites de trabajador aislado, tiempo, archivos y bytes existentes permanecen.

## Seguridad y evidencia

Se reutiliza parser DXF estricto y auditoría nativa de `cad_revision`. Sólo INSERT de bloque superior explícito, no dinámico/XREF/anidado/MINSERT, escala uniforme positiva, WCS planar, atributos simples vinculados a ATTDEF inequívoco, ID único, capas activas/imprimibles, sin flags ocultos/constantes/especiales, datos extendidos, campos, mtext ni fórmulas dependientes en el bloque de equipo. El texto debe ser literal imprimible, sin comandos de formato o expresión DXF. Las interpolaciones, escapes, descripciones multilínea, alineaciones FIT/ALIGNED y unidades no acordes se bloquean. No se redibuja ni serializa un CAD: sobre los pares ASCII se modifica exclusivamente la línea de valor group 1 de cada ATTRIB aprobado, con su EOL original. Se comprueban todos los bytes fuera de esos valores, y se vuelve a leer cada campo con identidad, handles, layout, posición y unidad intactos. Los handles exactos y offsets se incluyen en la revisión.

El ZIP mixto incorpora explícitamente el DXF original inalterado para que Expediente de cambio pueda releer fuente + copia y repetir, bajo el mismo contrato, los cambios exactos byte por byte. El recibo vincula ambos hashes y tamaños. El expediente reabre la fuente y copia en el proceso aislado, verifica cobertura y propuestas de origen, reconstruye los bytes autorizados y rechaza cualquier cambio ajeno incluso si se recalcularon hashes autocertificados. Las copias tabulares se releen como antes. El expediente de control de entrega sigue tratando los vínculos a láminas PDF/DXF como metadatos, nunca como revisión gráfica del plano. Los estados de revisión humana y aprobación profesional no cambian. No compartir ZIP con personas no autorizadas para ver la fuente DXF original.

**Límites comerciales reales:** un DXF pequeño por rol/layout, DXF texto exclusivamente (no DWG), ninguna geometría o diseño de instalaciones, no ajuste visual de texto, visibilidad efectiva en viewport o CTB/plot, no sincronización automática del PDF ni asociación automática de un bloque con la lámina vinculada por el control. Los metadatos sólo prueban identidad y revisión declaradas. Las firmas/hash de recibo no autentican fuentes externas ni la aprobación; el original exacto suministrado es el que se compara. Aún no probado con archivos de clientes y plantillas CAD reales.

## Pruebas

`cd backend && python -m pytest -q tests/test_release_dxf.py tests/test_release_closure.py tests/test_release_ledger.py tests/test_release_worker_isolation.py tests/test_release_xlsx.py tests/test_release_docx.py`

`cd frontend && CI=true npm test -- --watchAll=false --runInBand src/components/ReleaseClosure.test.js src/components/ReleaseLedger.test.js`

El caso de integración usa los activos demo reales, el worker multipart y el comprobador de expediente. Los casos adversarios incluyen IDs, arrays, capa no imprimible/oculta, xref/anidado, dependencia, fórmula, valor/unidad incorrectos y modificación no autorizada de geometría con hashes de recibo recalculados.
