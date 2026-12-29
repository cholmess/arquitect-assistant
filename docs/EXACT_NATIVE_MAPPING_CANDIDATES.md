# Candidatos de mapeo literal exacto (opt-in)

En Cierre de cambios, después de declarar explícitamente contrato aprobado,
roles y unidades (unidad fija declarada o columna de unidad exacta), elegir
cada CSV/XLSX/DOCX y su localizador exacto. Declarar alias locales si corresponde.
Con ID/columnas de valor aún vacíos, pulsar **Buscar candidato literal**. El
localizador se muestra antes de la acción. Si hay un único candidato literal,
leer la propuesta y pulsar **Confirmar y copiar candidato**. No se escriben
fuentes ni se confirma aprobación; las propuestas son borradores de mapeo.
La guía de encabezados y el mapeo manual permanecen disponibles.

El scanner usa los adaptadores estrictos existentes y sólo el archivo, hoja/
fila, tabla/fila o separador declarado. SHA exacto de fuente, contrato, alias,
unidades y localizador se ligan a la solicitud y a su respuesta. Se exige que
una única columna de ID tenga tokens únicos en las filas elegidas, con ID
local literal exacto una vez por cambio aplicable y sin alias/canónico
simultáneos. Para cada campo, una única columna independiente debe contener
exactamente el valor anterior o nuevo declarado para **todos** los cambios
aplicables. Unidad fija se contrasta con el contrato (no se observa en fuente);
unidad en columna se contrasta literalmente. No se eligen nombres similares,
no se adivina rol, no se infieren aliases ni se resuelve una coincidencia por
semántica. Si hay candidatos múltiples, alias ambiguos, ID ausente/duplicado,
celdas no literales, fórmulas, estructuras ocultas/no admitidas o unidad
contradictoria, se abstiene. Celdas complejas incluso ajenas a los cambios
pueden bloquear conservadoramente este flujo; volver al mapeo manual no
implica que el escritor admita la fuente.

La propuesta muestra ID y columnas, no filas ajenas ni valores históricos.
Sólo se copia por acción explícita si ID/columnas aún vacíos; modificaciones
posteriores de fuente/locator/alias/contrato invalidan el borrador copiado.
El navegador coteja huellas, forma y declaración exacta con la solicitud;
no es un segundo parser nativo. El backend es quien lee las celdas. Una
respuesta completamente coherente alterada no prueba mapeo correcto; la
verificación/exportación ordinaria sigue releyendo fuentes exactas. No se
autentica aprobación o autoría, ni prueba editabilidad por candidato. Sin
persistencia, auto-export ni garantía de coincidencia técnica.

Ruta de sólo lectura `/api/v1/office-format-triage/mapping-candidates`, una
fuente ≤1 MiB y solicitud ≤128 KiB; multipart ≤2 MiB, salida ≤512 KiB, worker
aislado existente. No se elevan límites generales ni se añade DXF/DWG.

## Medición sintética reproducible

`CHROMIUM_PATH=/path/to/chromium python scripts/smoke_guided_native_mapping.py`
con build frontend y dependencias backend existentes, misma sustitución
sintética de dos equipos y tres roles (CSV/XLSX/DOCX), localizadores/alias
conocidos. Los cuatro flujos produjeron **idénticos** hashes de contrato,
propuesta y mapeos de origen, 5 propuestas, 6 coberturas y copia ZIP verificada.

| Flujo | Controles totales | Entradas de mapeo | Clics de mapeo | Selecciones de archivo |
|---|---:|---:|---:|---:|
| Manual | 39 | 14 | 5 | 3 |
| Guiado literal | 46 | 11 | 15 | 3 |
| Guiado + unidad común | 44 | 8 | 16 | 3 |
| Candidato literal | 37 | 8 | 9 | 3 |

El candidato evita introducir seis etiquetas de columna de fuente (tres ID,
tres valores), y sólo reduce dos controles respecto al manual más rápido.
No es medición de trabajo humano, ahorro, ROI o rendimiento en documentos de
cliente. El localizador y los alias siguen siendo necesarios. Se necesitan
pruebas autorizadas de oficina y diversidad de fuentes reales para evaluar
cobertura de candidatos, abstenciones y tiempo humano.

Se abstienen también hojas con dimensiones ocultas/cero o ambiguas y tablas XLSX con contenido poblado bajo columnas sin encabezado declarado, para no omitir candidatos de identidad/valor. Cambiar la unidad declarada después de copiar un candidato limpia los campos copiados y exige buscarlos o declararlos nuevamente. El navegador rechaza candidatos estructuralmente contradictorios (incluido ID igual a una columna de unidad), pero una respuesta coherente que inventa una etiqueta plausible no demuestra equivalencia nativa: la prueba adversarial conserva esta distinción y exige que el preview ordinario independiente bloquee la columna de notas incorrecta antes de cualquier exportación.
