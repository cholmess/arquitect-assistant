# Cierre documental explícito (prototipo)

No calcula instalaciones, cantidades ni normativa. Comprueba que un cambio previamente autorizado se refleja **en el alcance declarado** de registros tabulares de especialidades independientes. Se requiere una carpeta CSV exportada por el profesional; no admite XLSX ni escribe geometría ni planos. El usuario declara la identidad y referencia de aprobación; el sistema no autentica a la persona ni sustituye firma profesional.

## Contrato
Enviar multipart POST a `/api/v1/release-closure/preview` con los campos `files` (CSV repetidos), `contract` y `mappings` (JSON). Ejemplo:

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

Se vuelve a leer y comparar todo antes de modificar una copia, y después se vuelve a verificar el cierre completo. ZIP de copias con `closure-evidence.json` (contrato, confirmación declarada, hashes de origen y destino, evidencia de celdas, verificación final). Se preserva cada byte fuera de los tokens aprobados. No se aceptan valores nuevos que parezcan fórmulas de hojas de cálculo. CSV de origen sólo confiables: las demás celdas se mantienen sin sanitizar para preservar el documento.

## Evaluación reproducible
`cd backend && python -m pytest tests/test_release_closure.py`

`python scripts/benchmark_release_closure.py`

El benchmark es sintético y no prueba precisión profesional, ahorro ni voluntad de pago. Antes de un piloto se necesitan documentos reales autorizados y comparativa contra la mejor herramienta existente, además de revisión humana profesional.

### Barreras adicionales de revisión
- Se bloquean alias superpuestos (incluidos nombres canónicos reutilizados como alias de otro ID) incluso fuera de las celdas a editar. En este contrato conservador no hay cadenas de alias: usa un identificador local inequívoco.
- Se bloquea la misma secuencia de bytes presentada como dos artefactos fuente independientes; dos fuentes inicialmente distintas pueden coincidir legítimamente después de la edición. Diferentes hashes no demuestran independencia profesional.
- Se rechazan fórmulas nuevas también con prefijos Unicode compatibles o invisibles. Las celdas originales que parecen fórmulas se enumeran como advertencias, sin sanitizar ni mutar sus bytes. No abrir insumos no confiables en una hoja de cálculo; la representación CSV no garantiza que Excel preserve identificadores largos o ceros iniciales.
