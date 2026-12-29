# Vincular una declaración a su fuente escrita (operador local, prototipo)

El contrato de cierre conserva la declaración `approved_by`, `approval_ref`, cambios y roles, pero **no prueba cuál texto original se leyó**. Este operador opcional vincula los literales seleccionados al TXT UTF-8 original y al contrato exacto; no cambia el contrato ni habilita el exportador nativo. No incorpora nuevas rutas ni sube archivos.

## Uso

1. Conservar el archivo de decisión autorizado para uso local y el JSON de contrato de cierre efectivamente declarado. Leer la decisión completa en el editor nativo, incluidas negaciones, alcance, responsables y excepciones. No aceptar el contenido como autorización por el hecho de que una cadena exista.
2. Numerar líneas físicas desde 1 (LF o CRLF). Seleccionar **una línea distinta por cada cambio** donde aparezcan literalmente, una sola vez y sin solaparse, `id`, `field`, `old`, `new`, `unit`. Seleccionar otras dos líneas distintas para responsable y referencia. La coincidencia es exacta, sensible a mayúsculas y sin normalización; las líneas seleccionadas duplicadas se rechazan. Al delimitar tokens se abstiene ante signos, separadores decimales o agrupaciones numéricas adyacentes, incluso variantes Unicode; no modifica los bytes seleccionados ni convierte valores. Si la fuente reparte las afirmaciones en párrafos o repite los valores, abstenerse de este operador y usar revisión documental manual.
3. Confirmar explícitamente, como declaración del operador, que la relación entre los literales seleccionados se revisó. Crear `selection.json`, sustituyendo las dos huellas por SHA-256 de **los bytes completos**, no por el digest semántico del contrato. El ejemplo de abajo utiliza la decisión ficticia del paquete Lumen, no prueba aprobación real:

```json
{
  "schema": "decision-source-selection/v1",
  "source_sha256": "<SHA-256 decision-documental.txt>",
  "contract_raw_sha256": "<SHA-256 contract.json>",
  "relation_declared": true,
  "approved_by_line": 3,
  "approval_ref_line": 2,
  "changes": [{"id": "LUM-CTRL-08", "field": "modelo_controlador", "physical_line": 5}]
}
```

```sh
sha256sum decision-documental.txt contract.json
nl -ba decision-documental.txt
python scripts/decision_source_binding.py decision-documental.txt contract.json selection.json --output decision-binding.json
python scripts/decision_source_binding.py decision-documental.txt contract.json selection.json --verify decision-binding.json
```

La salida declara `declared_decision_literals_observed_review_required`; contiene SHA de fuente, contrato bruto y canónico, selección bruta, cada línea y cada literal, offsets UTF-8 absolutos con inicio inclusivo y final exclusivo. La segunda ejecución exige nuevamente los originales y reproduce el informe determinista íntegro; una edición incluso de espacios fuera del alcance cambia la huella y exige nueva selección. El informe no contiene los fragmentos de texto; permite comprobarlos directamente contra la fuente. No se sobrescriben archivos existentes. Se rechaza también el cambio de identidad, tamaño o tiempos del archivo durante su lectura; la salida se publica como archivo privado nuevo en un directorio local de confianza.

**Límites intencionales:** TXT sencillo hasta 128 KiB, 5.000 líneas, 4.096 bytes por línea, contrato hasta 128 KiB, selección hasta 64 KiB, 100 cambios, recibo hasta 256 KiB. LF/CRLF; no BOM, caracteres de control (salvo tabulación y finales de línea) ni controles bidi. Los roles requeridos y alias no se cotejan con el TXT; no se infiere equivalencia de unidades, dirección del cambio, intención, autoridad, firma, vigencia de emisión, cumplimiento o aprobación profesional. En particular, un texto que diga “NO cambiar X a Y” o invierta el orden puede contener los mismos literales y producir evidencia literal; **la relación semántica sigue pendiente de la revisión humana, incluso tras replay**. No incorporar este resultado como condición de aprobación ni modificar estados de proyecto. Un informe aislado sin los originales no demuestra ni siquiera replay. No persistir fuentes en servicios externos.

## Evidencia reproducible

El caso sintético distribuido en `frontend/public/examples/office-from-scratch/lumen-prueba-oficina.zip` incluye `decision-documental.txt` (1.204 bytes, SHA `29d0d7524e41e1a926c73a1b76d4b84eedd855a7b820b7c061ae0b96c2c2e626`). Una selección explícita de líneas 2, 3 y 5 y un contrato declarado compatible produce siete literales exactos para un cambio. Las pruebas cortan los bytes originales de cada span y los comparan independientemente con los valores del contrato, prueban replay, offsets multibyte, CRLF, cambios múltiples, falsificaciones rehasheadas, líneas repetidas, tokens parciales, controles, negación no interpretada y no sobrescritura. No hay una medición de ahorro/ROI real ni una validación de decisiones profesionales.

```sh
PYTHONPATH=backend python -m pytest -q backend/tests/test_decision_source_binding.py
```

### Pantalla opcional (todo en la pestaña)

En Cierre de cambios, completa primero la declaración del contrato; abre **Opcional: vincular fuente escrita de decisión**. Selecciona el TXT local, lee las líneas numeradas y elige las tres (o más) líneas exactas. Comprueba coincidencias: se muestran el texto original, cada literal y sus offsets de bytes antes de confirmar explícitamente la relación. Sólo después se puede preparar un recibo local. Descarga el recibo, selección y contrato exacto (este último reproduce el JSON que el formulario actual ya usa cuando solicita un cierre). Conserva el TXT original; reproducir de forma independiente con el comando CLI anterior usando los nombres descargados. Cambiar el contrato o reemplazar el TXT, aunque conserve su nombre, invalida el resultado. No hay solicitudes de red, almacenamiento de fuentes ni mutación del contrato por esta pantalla. Si la sintaxis Unicode no coincide con la versión local del verificador, el replay falla y se requiere revisión manual, no se considera comprobado.

Prueba de Chromium a 390 px con el caso Lumen original y una variante sintética CRLF con caracteres Unicode astrales y decimales literales con signo: siete literales observados, tres descargas exactas reproducidas tanto por el núcleo Python como por un proceso CLI independiente, relación negada/invertida sigue con aviso de revisión pendiente, fuente con token parcial rechazada. Revocar el consentimiento, reemplazar el TXT del mismo nombre o cambiar el contrato durante una huella pendiente invalida el resultado; un TXT sobre 128 KiB se rechaza. Una línea larga con texto semejante a HTML se mostró como texto sin desbordamiento ni ejecución. Cero solicitudes de red adicionales, POST, escritura de fuentes, localStorage o sessionStorage; no habilita el escritor. No mide tiempo de trabajo humano y no establece autoridad. La selección manual de líneas no reduce el trabajo de interpretar una decisión; reduce la repetición al usar el contrato actual y evita anotar offsets/hashes a mano.
