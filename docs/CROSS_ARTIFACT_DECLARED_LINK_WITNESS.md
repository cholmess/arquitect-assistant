# Vínculo documental literal entre recibos (operador local, v1)

Este paso evita cotejar manualmente el mismo texto entre las distintas filas de
cierre y la etiqueta de una lámina nativa, **no reemplaza la revisión de los
archivos reales**. El operador declara de forma expresa qué cambio del contrato
corresponde a una ocurrencia IFC en una vista/lámina concreta. Sólo acepta
cambios de unidad literal `texto` y Tag IFC literal; no interpreta qué significa
el campo ni infiere identidad técnica, alias, equivalencia histórica o alcance.

## Entrada y uso

1. Conserva el JSON exacto `closure-evidence.json` del ZIP de cierre emitido y el
   recibo JSON exacto generado por el operador nativo IFC con etiquetas Tag
   (`declared-ifc-native-literal-tags-receipt/v1`). Opcionalmente conserva el
   recibo del IFC anterior, que debe tener SHA de fuente distinto.
2. Calcula y conserva los SHA-256 de los JSON **en bytes**, y sus tamaños. No
   reserialices los recibos. Revisa las filas y declara los vínculos concretos
   en un archivo JSON nuevo: no se eligen automáticamente por nombre/valor.
3. Ejecuta desde un entorno local autorizado, con las dependencias actuales
   del backend. El comando sólo lee las entradas indicadas y emite un JSON
   determinista en stdout (sin salto de línea). No monta rutas, no lanza
   trabajadores, no modifica fuentes, ni necesita enviar información externa.

```sh
set -o noclobber
python -B scripts/declared_link_witness.py cierre.json nativo-actual.json vinculos.json \
  --prior-native-receipt nativo-anterior.json > testigo-vinculos.json
```

El argumento histórico se omite si no hay recibo previo. En ese caso usa
`prior_receipt_raw: null` y `prior: null` en cada vínculo.

La forma exacta del JSON de vínculos es (los valores entre signos angulares
son indicaciones para reemplazar con valores observados o declarados; no es
una entrada ejecutable ni preaprobada):

```json
{
  "schema": "cross-artifact-declared-link-request/v1",
  "closure_receipt_raw": {"bytes": 0, "sha256": "<SHA raw closure>"},
  "current_receipt_raw": {"bytes": 0, "sha256": "<SHA raw native current>"},
  "prior_receipt_raw": null,
  "links": [
    {
      "canonical_id": "<contract.id>",
      "field": "<contract.field>",
      "unit": "texto",
      "current": {
        "source_sha256": "<native receipt source.sha256>",
        "view_id": "<native sheet view_id>",
        "sheet_id": "<native sheet sheet_id>",
        "occurrence": {"step_id": 0, "guid": "<literal GUID>", "type": "<literal IFC class>"},
        "tag": "<literal Tag from selected label>"
      },
      "prior": null,
      "declaration_reference": "<explicit relation declaration, note or reference>"
    }
  ]
}
```

Si se declara un Tag histórico, la estructura `prior` es idéntica a `current`
pero debe salir del recibo histórico explícitamente fijado. No se empareja por
GUID ni por Tag. Cada clave de cambio y cada etiqueta seleccionada es única
en esta versión (se rechazan repeticiones en vez de resolverlas por inferencia).
Una cobertura parcial queda explícita en el contador de cambios sin vínculo.

## Qué prueba y qué no

El resultado `receipt_declarations_consistent_human_review_required` significa
que los recibos pasan los validadores estructurales existentes; que el valor
nuevo literal declarado en todas las dependencias requeridas coincide con la
etiqueta actual seleccionada; y, sólo si se eligió un recibo previo, que el valor
anterior **declarado en el contrato** coincide con esa etiqueta histórica
explícita. Las filas Office conservan el estado previo declarado (incluido
`already_current`), la referencia nativa declarada y SHA de cada copia. Las
etiquetas conservan ocurrencia, fuente, vista, lámina y SHA de ambos miembros
DXF/PDF declarados. Los recibos nativos no prueban aquí la revisión de la
lámina. No se leen los archivos originales, copias Office, PDF/DXF ni ZIP:
los hashes internos y fijados no autentican a sus autores ni demuestran
verificaciones independientes nuevas. No se infiere aprobación, revisión de
contenido, vigencia, coordinación técnica, intensidad de cambios o cobertura
de todo el proyecto. Un resultado coherente puede provenir de recibos
internamente consistentes pero falsamente declarados. Para prueba independiente
real deben repetirse los verificadores de cada flujo con sus originales.

El límite de cierre es el existente (8 MiB de JSON), cada recibo nativo 128 KiB,
vínculos 128 KiB/100 filas y salida 512 KiB. Rechaza claves duplicadas, fuentes
obsoletas respecto al pin, cambios desconocidos, rol requerido ausente,
etiquetas no declaradas en esa vista/lámina, identidad distinta, valores/unidad
distintos, flags incompatibles y entradas no regulares/symlink. No se ejecutan
rutas declaradas en JSON.

Prueba sintética: `pytest -q backend/tests/test_declared_link_witness.py`.
Reutiliza productores públicos sintéticos para CSV/XLSX/DOCX y dos fuentes IFC
anterior/actual con Tag MX-A/MX-B; ejecuta y verifica sus artefactos reales antes
de comparar los recibos. Una relación explícita sustituye tres comparaciones de
rol más una comparación de Tag previa/actual, conserva los hashes y detecta
contradicciones. No se ha medido reducción de tiempo humano ni de controles
totales en una oficina o en una sesión ciega: la preparación de vínculos sigue
siendo manual. No equivale a una orden agente unificada o una prueba de ROI.
