# Cierre documental explícito (prototipo)

No calcula instalaciones, cantidades ni normativa. Comprueba que un cambio previamente autorizado se refleja **en el alcance declarado** de registros tabulares de especialidades independientes. Se requieren CSV, libros XLSX o tablas directas de DOCX entregados por el profesional, con mapeos declarados; no escribe geometría ni planos. El usuario declara la identidad y referencia de aprobación; el sistema no autentica a la persona ni sustituye firma profesional.

## Contrato
Enviar multipart POST a `/api/v1/release-closure/preview` con los campos `files` (CSV/XLSX/DOCX repetidos), `contract` y `mappings` (JSON). Ejemplo:

```json
{
  "approved": true,
  "approved_by": "Profesional responsable",
  "approval_ref": "CO-42",
  "changes": [{
    "id": "FX-01",
    "field": "modelo",
    "old": "X-100",
    "new": "X-200",
    "unit": "texto",
    "required_roles": ["schedule", "boq", "spec_register"]
  }]
}
```

El usuario declara todos los roles afectados. Hay exactamente un archivo por rol en este prototipo; deben incluirse todos los archivos requeridos. Ejemplo de mapeo para un archivo:

```json
{
  "cuadro.csv": {
    "role": "schedule",
    "delimiter": ";",
    "id_column": "Código",
    "aliases": {"FX-01": "A-101"},
    "fields": {"modelo": {"value_column": "Modelo", "fixed_unit": "texto"}}
  }
}
```

Alternativa a `fixed_unit`: `unit_column` con el encabezado de una columna real. Sin conversiones ni coincidencias difusas. Valores como cadenas exactas; por ejemplo "1.00" y "1" no se consideran equivalentes. Los números de registro incluyen encabezado y cuentan registros CSV lógicos, no líneas físicas. UTF-8 con/sin BOM, coma y punto y coma. El archivo original no se modifica.

La vista previa incluye propuestas con ID hash, cobertura de todas las dependencias declaradas, valores observados, número de registro, columna, hash de origen, bloqueos y hash de revisión. Se distingue una celda ya actualizada de una propuesta; valor no esperado, ID ausente o duplicado, unidad inconsistente, alias ambiguo o rol ausente bloquea la emisión entera. Una aprobación parcial nunca produce una copia denominada cierre.

POST `/api/v1/release-closure/export` con los mismos datos y `confirmation` JSON:

```json
{
  "preview_sha256": "<hash exactamente revisado>",
  "approved_proposal_ids": ["<todos los proposal_id revisados>"]
}
```

Se vuelve a leer y comparar todo antes de modificar una copia, y después se vuelve a verificar el cierre completo. ZIP de copias con `closure-evidence.json` (contrato, confirmación declarada, hashes de origen y destino, evidencia de celdas, verificación final). CSV: se preserva cada byte fuera de los tokens aprobados. XLSX: se conserva el contenido descomprimido de cada miembro ajeno al cambio y los bytes de la hoja fuera de las celdas aprobadas; el contenedor ZIP se vuelve a comprimir. No se aceptan valores nuevos que parezcan fórmulas de hojas de cálculo. CSV de origen sólo confiables: las demás celdas se mantienen sin sanitizar para preservar el documento.

## Libros XLSX: escritura nativa acotada o instrucciones
Para XLSX, reemplaza `delimiter` por la hoja exacta y fila de encabezados física:

```json
{
  "cuadro.xlsx": {
    "role": "schedule",
    "worksheet": "Equipos",
    "header_row": 2,
    "id_column": "Código",
    "aliases": {"FX-01": "A-101"},
    "fields": {"modelo": {"value_column": "Modelo", "fixed_unit": "texto"}}
  }
}
```

La evidencia incluye `worksheet`, `worksheet_row`, `cell_reference` (p.ej. B3) y el tipo real del valor. El identificador, unidad y celda deben ser inequívocos, no combinados ni calculados. Formatos numéricos nativos generales o decimales acotados; no se convierten unidades ni tipos, y no se interpreta el formato visual como el dato. Las cadenas inline simples se reemplazan en su propia celda; las cadenas compartidas sólo pueden cambiar a una entrada simple, única y ya existente en la tabla compartida (no se inventan entradas ni se altera su conteo). Se comprueba que la escritura cambia sólo el rango de bytes de la celda y se vuelve a leer todo el alcance del contrato. Los archivos sin cambios permanecen idénticos.

**Modo de sólo lectura.** Libros con fórmulas (incluso en otra hoja), cadenas de cálculo, protecciones, validaciones o tablas estructuradas requieren actualización manual: no podemos garantizar recálculo ni dependencias. La vista previa devuelve las instrucciones exactas y bloquea el ZIP de cierre. También se bloquean celdas ambiguas, fechas/formato numérico no autorizado, texto enriquecido o secuencias de escape no verificables. Macros, conexiones externas, objetos activos y archivos ZIP/XML inseguros se rechazan. Límite de 1 MB comprimido por archivo, 16 MB descomprimidos por XLSX, 256 miembros, hasta 5.000 filas y 100 columnas interpretadas de la hoja declarada. No se afirma compatibilidad con cualquier XLSX ni equivalencia de fórmulas, resultados de cálculo o presentación de Excel. No abrir insumos no confiables.

Una vez ejecutadas manualmente las instrucciones, revisa los registros y vuelve a ejecutar el control. Los libros con características no admitidas siguen bloqueando el cierre nativo aunque sus valores escalares coincidan.

## Especificaciones técnicas Word (DOCX)
El contrato admite un registro de especificaciones técnicas independiente, como una tabla de equipos en EETT. No se busca texto libre, no se infieren IDs a partir de párrafos, no se actualizan controles de contenido.

```json
{
  "eett.docx": {
    "role": "spec_register",
    "table_index": 2,
    "header_row": 1,
    "id_column": "ID",
    "aliases": {"FX-01": "P-01"},
    "fields": {"modelo": {"value_column": "Modelo", "unit_column": "Unidad"}}
  }
}
```

`table_index` cuenta, desde 1, exclusivamente las tablas directas del cuerpo del documento; `header_row` cuenta la fila física de esa tabla. La evidencia incluye tabla, fila, columna y referencia `T2:R3C2`. Se requiere una grilla rectangular sin celdas combinadas, filas envueltas ni tablas anidadas. Encabezados, identificadores y unidades se aceptan sólo cuando son textos escalares inequívocos. Para una sustitución automática, la celda de valor debe contener exactamente un párrafo, un run de texto y un nodo de texto; sólo se modifican los bytes internos de ese nodo (escapando XML). Se conservan el formato del run, los párrafos, otras celdas y tablas, miembros ZIP ajenos al cambio y texto libre incluso si contiene el mismo valor anterior. La composición o paginación de Word puede cambiar si cambia la longitud; no se certifica fidelidad visual.

**Sólo lectura:** varios runs de texto plano con coincidencia exacta producen una instrucción manual de coordenada y valor sin ZIP de cierre. Campos dinámicos, revisiones, protecciones o contenido enlazado en el documento requieren revisión manual; celdas complejas o ambiguas se bloquean. No se interpretan combinaciones, texto enriquecido complejo, imágenes, referencias ni cálculos. Macros, vínculos externos, objetos activos y paquetes inseguros se rechazan. Los mismos límites ZIP/XML de XLSX se aplican a DOCX, con hasta 100 tablas directas y una tabla declarada de hasta 5.000 filas de datos y 100 columnas. El archivo de revisión descargable no afirma cierre ni certifica EETT.

## Evaluación reproducible
`cd backend && python -m pytest tests/test_release_closure.py tests/test_release_xlsx.py tests/test_release_docx.py`

`python scripts/benchmark_release_closure.py`

El benchmark es sintético y no prueba precisión profesional, ahorro ni voluntad de pago. Antes de un piloto se necesitan documentos reales autorizados y comparativa contra la mejor herramienta existente, además de revisión humana profesional.

### Barreras adicionales de revisión
- Se bloquean alias superpuestos (incluidos nombres canónicos reutilizados como alias de otro ID) incluso fuera de las celdas a editar. En este contrato conservador no hay cadenas de alias: usa un identificador local inequívoco.
- Se bloquea la misma secuencia de bytes presentada como dos artefactos fuente independientes; dos fuentes inicialmente distintas pueden coincidir legítimamente después de la edición. Diferentes hashes no demuestran independencia profesional.
- Se rechazan fórmulas nuevas también con prefijos Unicode compatibles o invisibles. Las celdas originales que parecen fórmulas se enumeran como advertencias, sin sanitizar ni mutar sus bytes. No abrir insumos no confiables en una hoja de cálculo; la representación CSV no garantiza que Excel preserve identificadores largos o ceros iniciales.
