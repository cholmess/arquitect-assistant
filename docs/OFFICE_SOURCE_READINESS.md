# Diagnóstico local de fuentes antes del piloto

Antes de construir un caso, el coordinador puede revisar un paquete exacto de archivos **expresamente seleccionados** en su equipo Linux, sin cargar originales al servicio ni generar derivados. No es una evaluación de elegibilidad comercial ni de cobertura.

1. Crea un JSON UTF-8 (el nombre y rol son declaraciones, no clasificación automática):

```json
{
  "schema": "office-source-readiness/v1",
  "sources": [
    {"name":"equipos.csv","role":"equipamiento","purpose":"native_register","permission_declared":true,"locator":{"delimiter":";"}},
    {"name":"presupuesto.xlsx","role":"presupuesto","purpose":"native_register","permission_declared":true,"locator":{"worksheet":"Detalle","header_row":1}},
    {"name":"arquitectura.ifc","role":"arquitectura","purpose":"ifc_model","permission_declared":true,"locator":null},
    {"name":"papel.dxf","role":"vineta","purpose":"paper_template","permission_declared":false,"locator":null},
    {"name":"actual.pdf","role":"arquitectura","purpose":"pdf_issue","permission_declared":true,"locator":null}
  ]
}
```

Los roles son etiquetas ASCII explícitas (por ejemplo, `vineta` en vez de `viñeta`). Se admiten los propósitos `native_register`, `paper_template`, `ifc_model`, `pdf_issue`, `other`. Un registro puede omitir localizador (`null`); para DOCX usar `table_index` y `header_row`, para DXF `layout` y `block`. No se aceptan mapeos ni instrucciones libres.

2. Desde el repositorio, con las dependencias backend instaladas:

```sh
python scripts/office_source_readiness.py fuentes.json /ruta/local/originales --output /ruta/local/diagnostico.json
```

Hasta 12 archivos, nombres simples y únicos, no enlaces simbólicos/duros, 32 MiB agregado, 1 MiB por registro nativo, 15 MiB plantilla DXF y 16 MiB otras fuentes/IFC ordinario. La declaración de permiso debe ser verdadera antes de leer; no autentica el permiso. La salida debe ser nueva, se publica de forma atómica y privada. No hay búsqueda de directorios ni consulta de destinos externos, tampoco se abre o convierte DWG o HTML. PDF sólo tiene identidad SHA/tamaño; no lectura de identidad de lámina. IFC usa catálogo acotado, no compilación. Los trabajadores existentes conservan sus límites; en archivos fuera de tamaño no se calcula SHA. No exporta encabezados, valores, texto de planos, GUID o etiquetas observadas, sólo nombre/rol declarados, hash, tamaño, conteos y códigos locales.

3. Interpreta los estados:
   - `permission_pending`, `missing_source`, `source_unreadable`, `size_blocked`: resolver acceso/original exacto; no concluir que las obligaciones faltantes estén resueltas.
   - `manual_or_author_export_review`, `inventory_blocked`, `unsupported_format`: revisar el diagnóstico estricto local, solicitar fuente/exportación autorizada o registrar una obligación manual explícita; nunca sustituir u omitir automáticamente. Una fórmula no se evalúa.
   - `locator_pending`, `observed_shape_mapping_pending`, `observed_template_selection_pending`, `observed_ifc_scope_pending`, `pdf_identity_review_pending`: sólo evidencia parcial; falta selección/mapeo/autoridad, previsualización y verificación ordinaria. Ningún estado significa listo para escribir, emitir o aprobar.

El denominador de este diagnóstico es el **número de fuentes declaradas**, no el número de obligaciones D/E/M/P del piloto. No calcula cobertura ni tiempo ahorrado. Para eso, declarar primero la obligación documental, el contrato/fuente/mapeo exacto y evidencia independiente conforme al [checklist de compatibilidad](PILOT_SOURCE_COMPATIBILITY.md), [triage de Office](OFFICE_FORMAT_TRIAGE.md) y guías de operador. Todo cambio de bytes requiere diagnóstico nuevo, no se autentica la revisión vigente.

La lectura local coteja identidad de archivo regular, tamaño, inode y metadatos
del descriptor abierto **antes de leer bytes**, además de la comprobación
durante y después de la captura. Una sustitución detectada aborta el paquete;
una fuente con permiso pendiente no se consulta por nombre. El diagnóstico
sólo agrega códigos fijos conocidos y conteos numéricos del trabajador cuyo
formato, localizador, identidad y estado de sólo lectura coinciden con la
solicitud. Respuestas contradictorias se bloquean sin reproducir su texto.
Encabezados vacíos, bloques sin etiquetas observables y filas ocultas
observadas también quedan en revisión manual; no se afirma que otras
estructuras, fórmulas o dependencias sean editables.
